"""Commercial Intelligence (V0.3) — Affiliate Alpha Lab.

Stdlib apenas. Objetivo: importar observações de produtos de fontes
comerciais autorizadas, sem inventar dados.

Regras de proveniência (não negociáveis):
- Campo ausente na fonte vira None (nunca 0 nem valor presumido).
- `data_kind` = "real" (payload de API/exportação oficial) ou "demo"
  (fixture demonstrativa, explicitamente marcada). Estimativas do
  operador (premissas de conversão/custo) vivem separadas e são
  rotuladas como estimativas em rankings e briefings.
- Comissão só existe quando a fonte/exportação a informa; APIs de
  catálogo (Amazon PA-API, ML, Shopee) normalmente não a expõem.
- Nenhum scraping: somente payloads de APIs/exportações oficiais.
  Fetch ao vivo apenas onde há endpoint oficial utilizável
  (Mercado Livre item); demais fontes exigem credenciais do usuário.
"""

import argparse
import csv
import json
import math
import os
import re
import sqlite3
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import affiliate as core

DATA_KINDS = ("real", "demo")
PRODUCT_KINDS = ("physical", "digital")


class SourceUnavailable(RuntimeError):
    """Fonte não utilizável agora (sem credenciais, HTTP de erro, etc.)."""


# ---------------------------------------------------------------- fontes --

SOURCE_META = {
    "amazon": {
        "label": "Amazon",
        "product_kinds": ["physical", "digital"],
        "env": ["AMAZON_ACCESS_KEY_ID", "AMAZON_SECRET_ACCESS_KEY",
                "AMAZON_CREDENTIAL_VERSION", "AMAZON_PARTNER_TAG"],
        "credentials_required": True,
        "live": "requires_credentials",
        "notes": "Creators API (sucessora da PA-API): exige conta Associates aceita, "
                 "vendas qualificadas e credenciais (Credential ID/Secret/Version) geradas "
                 "no Associates Central; o Partner Tag sozinho só monta links de afiliado. "
                 "Payloads oficiais/exportações são aceitos; sem scraping de amazon.com.",
    },
    "mercadolivre": {
        "label": "Mercado Livre",
        "product_kinds": ["physical"],
        "env": ["MERCADOLIBRE_ACCESS_TOKEN"],
        "credentials_required": False,
        "live": "public_endpoint",
        "notes": "API oficial (api.mercadolibre.com). Busca/item sem token retornam 403: "
                 "crie um app gratuito em developers.mercadolibre.com.br e configure "
                 "MERCADOLIBRE_ACCESS_TOKEN (env) ou rode configure_ml_token.py "
                 "(Credential Manager). O token nunca é impresso nem gravado no projeto.",
    },
    "shopee": {
        "label": "Shopee",
        "product_kinds": ["physical"],
        "env": ["SHOPEE_PARTNER_ID", "SHOPEE_PARTNER_KEY", "SHOPEE_SHOP_ID", "SHOPEE_ACCESS_TOKEN"],
        "credentials_required": True,
        "live": "requires_credentials",
        "notes": "Open Platform/lojas parceiras exigem credenciais. Aceita "
                 "payloads oficiais e exportações autorizadas.",
    },
    "hotmart": {
        "label": "Hotmart",
        "product_kinds": ["digital"],
        "env": ["HOTMART_CLIENT_ID", "HOTMART_CLIENT_SECRET", "HOTMART_ACCESS_TOKEN"],
        "credentials_required": True,
        "live": "requires_credentials",
        "notes": "Produtos digitais de produtores/afiliados. Comissão somente "
                 "quando a API/exportação autorizada a informa.",
    },
    "kiwify": {
        "label": "Kiwify",
        "product_kinds": ["digital"],
        "env": ["KIWIFY_API_TOKEN"],
        "credentials_required": True,
        "live": "requires_credentials",
        "notes": "Produtos digitais. Comissão somente quando a fonte a informa.",
    },
}


def source_status(env=None):
    """Status por fonte. Expõe apenas nomes de variáveis e booleanos."""
    env = os.environ if env is None else env
    out = []
    for key, meta in SOURCE_META.items():
        present = [n for n in meta["env"] if (env.get(n) or "").strip()]
        if key == "mercadolivre":
            configured = True  # endpoint público de item; token é opcional
        else:
            configured = len(present) == len(meta["env"])
        out.append({
            "source": key,
            "label": meta["label"],
            "product_kinds": meta["product_kinds"],
            "credentials_required": meta["credentials_required"],
            "env_present": present,
            "env_missing": [n for n in meta["env"] if n not in present],
            "configured": configured,
            "live_fetch": meta["live"],
            "notes": meta["notes"],
        })
    return out


# -------------------------------------------------------------- validação --

def _dt(value, campo="data"):
    if isinstance(value, datetime):
        dt = value
    else:
        txt = str(value).strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(txt)
    if dt.tzinfo is None:
        raise ValueError(f"{campo} exige fuso horário: {value!r}")
    return dt.astimezone(timezone.utc)


def _money_cents(value):
    """BRL (major) -> centavos inteiros; None preservado; inválido levanta."""
    if value is None:
        return None
    return core.money(value)


def _price(value, currency):
    """Retorna (amount_float|None, currency|None, brl_cents|None)."""
    if value is None:
        return None, (str(currency).upper() if currency else None), None
    amount = float(value)
    if not math.isfinite(amount) or amount < 0:
        raise ValueError(f"preço inválido: {value!r}")
    cur = str(currency).upper() if currency else None
    cents = core.money(amount) if cur in (None, "BRL") else None
    if cur is None:
        cur = "BRL"  # campo *_brl ou preço sem moeda em payload BRL
    return round(amount, 2), cur, cents


def _rating(value):
    if value is None:
        return None
    r = float(value)
    if not math.isfinite(r) or not 0 <= r <= 5:
        raise ValueError(f"avaliação fora do intervalo 0-5: {value!r}")
    return r


def _int_ge0(value, campo):
    if value is None:
        return None
    n = int(value)
    if n < 0:
        raise ValueError(f"{campo} negativo: {value!r}")
    return n


def _url(value):
    if value in (None, ""):
        return None
    return core.valid_url(str(value))


def _bool(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    txt = str(value).strip().lower()
    if txt in ("true", "1", "active", "available", "in_stock", "em estoque"):
        return True
    if txt in ("false", "0", "inactive", "unavailable", "out_of_stock", "esgotado"):
        return False
    return None


def _percent_fraction(value):
    """commission_percent: fração 0-1; inteiro >1 é lido como pontos percentuais."""
    if value is None:
        return None
    x = float(value)
    if not math.isfinite(x) or x < 0:
        raise ValueError(f"comissão percentual inválida: {value!r}")
    if x > 1:
        if x > 100:
            raise ValueError(f"comissão percentual inválida: {value!r}")
        x = x / 100.0
    return round(x, 6)


def _commission(item):
    """Comissão explícita da fonte/exportação. Ausente -> (None, None, None)."""
    # Fixo em BRL (valor monetário principal)
    for field in ("commission_brl", "affiliate_commission_brl"):
        if item.get(field) is not None:
            return _money_cents(item[field]), None, "fixed_brl"
    if item.get("commission_cents") is not None:
        return _int_ge0(item["commission_cents"], "commission_cents"), None, "fixed_brl"
    if item.get("commission_brl_cents") is not None:
        return _int_ge0(item["commission_brl_cents"], "commission_brl_cents"), None, "fixed_brl"
    # Percentual
    for field in ("commission_percent", "commission_percentage", "commission"):
        if item.get(field) is not None:
            v = item[field]
            if isinstance(v, dict):
                if v.get("value") is not None and str(v.get("currency", "BRL")).upper() == "BRL":
                    return _money_cents(v["value"]), None, "fixed_brl"
                pct = v.get("percentage", v.get("percent", v.get("value")))
                if pct is not None:
                    return None, _percent_fraction(pct), "percent"
                continue
            return None, _percent_fraction(v), "percent"
    return None, None, None


def _generic(item):
    """Campos genéricos explícitos de exportações/payloads autorizados."""
    g = {}
    if item.get("product_kind") in PRODUCT_KINDS:
        g["product_kind"] = item["product_kind"]
    if item.get("benefit"):
        g["benefit"] = str(item["benefit"])[:500]
    elif item.get("description"):
        g["benefit"] = str(item["description"])[:500]
    g["url"] = _url(item.get("url") or item.get("permalink") or item.get("product_url"))
    g["affiliate_url"] = _url(item.get("affiliate_url"))
    g["rating"] = _rating(item.get("rating") if item.get("rating") is not None else item.get("rating_average"))
    g["reviews_count"] = _int_ge0(
        item.get("reviews_count", item.get("review_count", item.get("total_reviews"))), "reviews_count")
    g["demand_signal"] = _int_ge0(item.get("demand_signal"), "demand_signal")
    g["sold_quantity"] = _int_ge0(item.get("sold_quantity"), "sold_quantity")
    _img_raw = None
    for _f in ("image_url", "image", "thumbnail", "cover_image", "main_image", "photo", "picture"):
        if item.get(_f):
            _img_raw = item[_f]
            break
    if _img_raw is None and isinstance(item.get("pictures"), list) and item["pictures"]:
        _img_raw = item["pictures"][0]
    if _img_raw is None and isinstance(item.get("images"), list) and item["images"]:
        _img_raw = item["images"][0]
    if isinstance(_img_raw, dict):
        _img_raw = _img_raw.get("url") or _img_raw.get("src")
    g["image_url"] = _url(_img_raw) if _img_raw else None
    g["video_url"] = _url(item.get("video_url") or item.get("demo_video_url"))
    cents, pct, ctype = _commission(item)
    g["commission_cents_brl"], g["commission_percent"], g["commission_type"] = cents, pct, ctype
    if item.get("price_brl") is not None:
        amt, cur, c = _price(item["price_brl"], "BRL")
        g["price_amount"], g["currency"], g["price_cents_brl"] = amt, cur, c
    avail = _bool(item.get("available"))
    if avail is None:
        avail = _bool(item.get("in_stock"))
    if avail is None and item.get("status") is not None:
        # status só vira disponibilidade para valores inequívocos
        avail = _bool(item["status"]) if str(item["status"]).lower() in (
            "active", "inactive", "available", "unavailable") else None
    g["available"] = avail
    return g


def _build(source, item, g, *, pid, name, data_kind, collected_at, default_kind):
    if not pid:
        raise ValueError("id do produto ausente na fonte")
    if not name or not str(name).strip():
        raise ValueError("nome do produto ausente na fonte")
    obs = {
        "source": source,
        "source_product_id": str(pid),
        "name": str(name).strip(),
        "product_kind": g.get("product_kind") or default_kind,
        "data_kind": data_kind,
        "price_amount": g.get("price_amount"),
        "currency": g.get("currency"),
        "price_cents_brl": g.get("price_cents_brl"),
        "commission_cents_brl": g.get("commission_cents_brl"),
        "commission_percent": g.get("commission_percent"),
        "commission_type": g.get("commission_type"),
        "available": g.get("available"),
        "rating": g.get("rating"),
        "reviews_count": g.get("reviews_count"),
        "demand_signal": g.get("demand_signal"),
        "sold_quantity": g.get("sold_quantity"),
        "benefit": g.get("benefit"),
        "url": g.get("url"),
        "affiliate_url": g.get("affiliate_url"),
        "image_url": g.get("image_url"),
        "video_url": g.get("video_url"),
        "collected_at": collected_at.astimezone(timezone.utc).isoformat(),
        "source_observed_at": None,
        "raw": item,
    }
    if item.get("observed_at"):
        obs["source_observed_at"] = _dt(item["observed_at"], "observed_at").isoformat()
    return obs


def _wrapper_products(payload):
    meta = {}
    if isinstance(payload, list):
        return payload, meta
    if not isinstance(payload, dict):
        raise ValueError("payload deve ser objeto JSON ou lista")
    for k in ("data_kind", "collected_at", "source"):
        if payload.get(k) is not None:
            meta[k] = payload[k]
    for key in ("products", "items", "Items", "results", "data", "item_list"):
        v = payload.get(key)
        if isinstance(v, list):
            return v, meta
        if isinstance(v, dict) and isinstance(v.get("results"), list):
            return v["results"], meta
    if isinstance(payload.get("Items"), dict):
        return [payload["Items"]], meta
    for v in payload.values():  # ex.: SearchItemsResult.Items (Amazon PA-API)
        if isinstance(v, dict):
            for key in ("Items", "results", "products", "items"):
                if isinstance(v.get(key), list):
                    return v[key], meta
    return [payload], meta


# -------------------------------------------------------------- adaptadores --

class BaseAdapter:
    source = None
    default_kind = None

    def parse(self, payload, *, data_kind="real", collected_at=None, demo=False):
        """Retorna (observações, erros). Itens inválidos são pulados com erro."""
        items, meta = _wrapper_products(payload)
        kind = "demo" if demo else str(meta.get("data_kind") or data_kind)
        if kind not in DATA_KINDS:
            raise ValueError(f"data_kind inválido: {kind!r} (use real|demo)")
        collected = _dt(meta["collected_at"], "collected_at") if meta.get("collected_at") else (
            collected_at or datetime.now(timezone.utc))
        obs, errors = [], []
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(f"{self.source}[{i}]: item não é objeto")
                continue
            try:
                obs.append(self.parse_product(item, kind, collected))
            except Exception as exc:  # item inválido não vira dado inventado
                errors.append(f"{self.source}[{i}]: {exc}")
        return obs, errors

    def parse_product(self, item, data_kind, collected_at):
        raise NotImplementedError

    def fetch(self, *args, **kwargs):
        raise SourceUnavailable(
            f"{self.source}: fetch ao vivo exige credenciais/variáveis configuradas "
            f"(ver comando sources); importe payloads oficiais/exportações autorizadas.")


def _ssl_context():
    try:
        import truststore
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except Exception:
        return None


def _cred_read(name):
    """Lê credencial genérica do Windows Credential Manager (retorna None se ausente)."""
    try:
        import ctypes

        class _CRED(ctypes.Structure):
            _fields_ = [("Flags", ctypes.c_uint32), ("Type", ctypes.c_uint32),
                        ("TargetName", ctypes.c_wchar_p), ("Comment", ctypes.c_wchar_p),
                        ("LastWritten", ctypes.c_uint64), ("CredentialBlobSize", ctypes.c_uint32),
                        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                        ("Persist", ctypes.c_uint32), ("AttributeCount", ctypes.c_uint32),
                        ("Attributes", ctypes.c_void_p), ("TargetAlias", ctypes.c_wchar_p),
                        ("UserName", ctypes.c_wchar_p)]

        raw = ctypes.POINTER(_CRED)()
        advapi = ctypes.WinDLL("Advapi32.dll", use_last_error=True)
        if not advapi.CredReadW(name, 1, 0, ctypes.byref(raw)):
            return None
        try:
            item = raw.contents
            return ctypes.string_at(item.CredentialBlob, item.CredentialBlobSize).decode("utf-8")
        finally:
            advapi.CredFree(raw)
    except Exception:
        return None


def _ml_token():
    """Token do ML: variável de ambiente primeiro; senão Credential Manager."""
    env = (os.environ.get("MERCADOLIBRE_ACCESS_TOKEN") or "").strip()
    if env:
        return env
    try:
        return (_cred_read("AffiliateAlphaLab/mercadolivre-token") or "").strip() or None
    except Exception:
        return None


def _fetch_json(url, headers=None):
    req = urllib.request.Request(url, headers={"Accept": "application/json", **(headers or {})})
    ctx = _ssl_context()
    kwargs = {"timeout": 15, **({"context": ctx} if ctx is not None else {})}
    try:
        with urllib.request.urlopen(req, **kwargs) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        hint = " (verifique token/configuração da fonte)" if exc.code in (401, 403) else ""
        raise SourceUnavailable(f"HTTP {exc.code} em {urllib.parse.urlsplit(url).hostname}{hint}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise SourceUnavailable(f"falha de rede/JSON em {urllib.parse.urlsplit(url).hostname}: {type(exc).__name__}") from exc


class AmazonAdapter(BaseAdapter):
    source, default_kind = "amazon", "physical"

    def parse_product(self, item, data_kind, collected_at):
        g = _generic(item)
        info = item.get("ItemInfo") or {}
        title = ((info.get("Title") or {}).get("DisplayValue")
                 or item.get("title") or item.get("name"))
        feats = (info.get("Features") or {}).get("DisplayValue") or item.get("features")
        if not g.get("benefit") and feats:
            first = feats[0] if isinstance(feats, list) else feats
            if isinstance(first, dict):
                first = first.get("DisplayValue")
            if first:
                g["benefit"] = str(first)[:500]
        listings = ((item.get("Offers") or {}).get("Listings")) or []
        listing = listings[0] if listings else {}
        price = listing.get("Price") or {}
        if price.get("Amount") is not None and g.get("price_amount") is None:
            amt, cur, c = _price(price["Amount"], price.get("Currency"))
            g["price_amount"], g["currency"], g["price_cents_brl"] = amt, cur, c
        avail = listing.get("Availability")
        msg = avail.get("Message") if isinstance(avail, dict) else (str(avail) if avail else None)
        if g.get("available") is None and msg:
            low = msg.lower()
            if "currently unavailable" in low or "out of stock" in low:
                g["available"] = False
            elif "in stock" in low:
                g["available"] = True
        if not g.get("url") and item.get("DetailPageURL"):
            g["url"] = _url(item["DetailPageURL"])
        images = ((item.get("Images") or {}).get("Primary") or {}).get("Large") or {}
        if not g.get("image_url") and images.get("URL"):
            g["image_url"] = _url(images["URL"])
        return _build(self.source, item, g, pid=item.get("ASIN") or item.get("id"),
                      name=title, data_kind=data_kind, collected_at=collected_at,
                      default_kind=self.default_kind)


class MercadoLivreAdapter(BaseAdapter):
    source, default_kind = "mercadolivre", "physical"

    def parse_product(self, item, data_kind, collected_at):
        g = _generic(item)
        if item.get("price") is not None and g.get("price_amount") is None:
            amt, cur, c = _price(item["price"], item.get("currency_id"))
            g["price_amount"], g["currency"], g["price_cents_brl"] = amt, cur, c
        if g.get("available") is None and item.get("available_quantity") is not None:
            g["available"] = _int_ge0(item["available_quantity"], "available_quantity") > 0
        pics = item.get("pictures") or []
        if not g.get("image_url"):
            if pics and isinstance(pics[0], dict) and pics[0].get("url"):
                g["image_url"] = _url(pics[0]["url"])
            elif item.get("thumbnail"):
                g["image_url"] = _url(item["thumbnail"])
        reviews = item.get("reviews") if isinstance(item.get("reviews"), dict) else {}
        if g.get("rating") is None and reviews.get("rating_average") is not None:
            g["rating"] = _rating(reviews["rating_average"])
        if g.get("reviews_count") is None and reviews.get("total") is not None:
            g["reviews_count"] = _int_ge0(reviews["total"], "reviews.total")
        return _build(self.source, item, g, pid=item.get("id"),
                      name=item.get("title") or item.get("name"),
                      data_kind=data_kind, collected_at=collected_at,
                      default_kind=self.default_kind)

    def fetch_item(self, item_id, *, collected_at=None):
        item_id = str(item_id).strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]+", item_id):
            raise ValueError("item_id do Mercado Livre inválido")
        headers = {}
        token = _ml_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        data = _fetch_json(f"https://api.mercadolibre.com/items/{urllib.parse.quote(item_id)}", headers)
        obs, errors = self.parse(data, data_kind="real", collected_at=collected_at)
        if errors or not obs:
            raise SourceUnavailable(f"Mercado Livre: payload inválido ({'; '.join(errors)})")
        return obs[0]

    def search_products(self, query, limit=20, *, collected_at=None):
        """Busca oficial por termo (requer token em 2026: 403 sem MERCADOLIBRE_ACCESS_TOKEN).

        Retorna observações transitórias (sem salvar) para revisão na interface;
        salvar é uma ação explícita posterior.
        """
        q = str(query).strip()
        if not q:
            raise ValueError("termo de busca vazio")
        lim = max(1, min(50, int(limit)))
        headers = {}
        token = _ml_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        url = "https://api.mercadolibre.com/sites/MLB/search?" + urllib.parse.urlencode({"q": q, "limit": lim})
        data = _fetch_json(url, headers)
        items = data.get("results") or []
        obs = []
        for item in items:
            try:
                obs.append(self.parse_product(item, "real", collected_at or datetime.now(timezone.utc)))
            except Exception:
                continue
        return obs


class ShopeeAdapter(BaseAdapter):
    source, default_kind = "shopee", "physical"

    def parse_product(self, item, data_kind, collected_at):
        g = _generic(item)
        info = item.get("price_info") or {}
        if g.get("price_amount") is None and info.get("current_price") is not None:
            amt, cur, c = _price(info["current_price"], info.get("currency"))
            g["price_amount"], g["currency"], g["price_cents_brl"] = amt, cur, c
        if g.get("available") is None:
            stock = info.get("stock_info") or info.get("stock")
            if isinstance(stock, dict):
                stock = stock.get("current_stock", stock.get("stock"))
            if stock is not None:
                g["available"] = _int_ge0(stock, "stock") > 0
        if g.get("rating") is None and item.get("rating_star") is not None:
            g["rating"] = _rating(item["rating_star"])
        if g.get("reviews_count") is None:
            for f in ("total_review", "review_count"):
                if item.get(f) is not None:
                    g["reviews_count"] = _int_ge0(item[f], f)
                    break
        return _build(self.source, item, g,
                      pid=item.get("item_id") or item.get("id"),
                      name=item.get("item_name") or item.get("name"),
                      data_kind=data_kind, collected_at=collected_at,
                      default_kind=self.default_kind)


class HotmartAdapter(BaseAdapter):
    source, default_kind = "hotmart", "digital"

    def parse_product(self, item, data_kind, collected_at):
        g = _generic(item)
        price = item.get("price") if isinstance(item.get("price"), dict) else {}
        amount = price.get("value", price.get("amount"))
        if g.get("price_amount") is None and amount is not None:
            amt, cur, c = _price(amount, price.get("currency") or price.get("currency_iso"))
            g["price_amount"], g["currency"], g["price_cents_brl"] = amt, cur, c
        if not g.get("url"):
            g["url"] = _url(item.get("hotmart_url") or item.get("checkout_url") or item.get("sales_page_url"))
        return _build(self.source, item, g, pid=item.get("id") or item.get("product_id"),
                      name=item.get("name") or item.get("title"),
                      data_kind=data_kind, collected_at=collected_at,
                      default_kind=self.default_kind)


class KiwifyAdapter(BaseAdapter):
    source, default_kind = "kiwify", "digital"

    def parse_product(self, item, data_kind, collected_at):
        g = _generic(item)
        if g.get("price_cents_brl") is None and item.get("price_cents") is not None:
            cents = _int_ge0(item["price_cents"], "price_cents")
            g["price_cents_brl"], g["price_amount"], g["currency"] = cents, round(cents / 100, 2), "BRL"
        elif g.get("price_amount") is None and item.get("price") is not None:
            amt, cur, c = _price(item["price"], item.get("currency"))
            g["price_amount"], g["currency"], g["price_cents_brl"] = amt, cur, c
        if item.get("commission_cents") is not None and g.get("commission_cents_brl") is None:
            g["commission_cents_brl"] = _int_ge0(item["commission_cents"], "commission_cents")
            g["commission_type"] = "fixed_brl"
            g["commission_percent"] = None
        return _build(self.source, item, g, pid=item.get("id") or item.get("product_id"),
                      name=item.get("name") or item.get("title"),
                      data_kind=data_kind, collected_at=collected_at,
                      default_kind=self.default_kind)


ADAPTERS = {c.source: c() for c in
            (AmazonAdapter, MercadoLivreAdapter, ShopeeAdapter, HotmartAdapter, KiwifyAdapter)}


def get_adapter(source):
    a = ADAPTERS.get(str(source).lower())
    if a is None:
        raise ValueError(f"fonte desconhecida: {source!r} (use {sorted(ADAPTERS)})")
    return a


def infer_source(payload):
    if isinstance(payload, dict):
        if payload.get("source") in ADAPTERS:
            return payload["source"]
        products = _wrapper_products(payload)[0]
        item = next((p for p in products if isinstance(p, dict)), {})
        if item.get("ASIN") or item.get("Offers") or item.get("ItemInfo"):
            return "amazon"
        if item.get("permalink") or item.get("currency_id") or item.get("available_quantity") is not None:
            return "mercadolivre"
        if item.get("item_id") or item.get("price_info"):
            return "shopee"
    raise ValueError("fonte não identificada no payload; informe --source")


# ------------------------------------------------------- banco histórico --

HISTORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS observations(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 source TEXT NOT NULL, product_id TEXT NOT NULL, data_kind TEXT NOT NULL,
 collected_at TEXT NOT NULL, observed_at TEXT,
 payload TEXT NOT NULL, raw TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_obs_produto
 ON observations(source, product_id, collected_at, id);
"""


def history_connect(path):
    c = sqlite3.connect(path)
    c.executescript(HISTORY_SCHEMA)
    return c


def save_observations(conn, observations):
    with conn:
        conn.executemany(
            "INSERT INTO observations(source,product_id,data_kind,collected_at,observed_at,payload,raw)"
            " VALUES (?,?,?,?,?,?,?)",
            [(o["source"], o["source_product_id"], o["data_kind"], o["collected_at"],
              o.get("source_observed_at"), json.dumps(o, ensure_ascii=False),
              json.dumps(o.get("raw") or {}, ensure_ascii=False)) for o in observations])
    return len(observations)


def list_observations(conn, source=None):
    q = "SELECT payload FROM observations"
    args = ()
    if source:
        q += " WHERE source=?"; args = (source,)
    q += " ORDER BY collected_at, id"
    return [json.loads(r[0]) for r in conn.execute(q, args)]


def latest_observations(conn):
    latest = {}
    for o in list_observations(conn):
        latest[(o["source"], o["source_product_id"])] = o
    return list(latest.values())


def history_for(conn, source, product_id):
    return [json.loads(r[0]) for r in conn.execute(
        "SELECT payload FROM observations WHERE source=? AND product_id=? ORDER BY collected_at, id",
        (source, str(product_id)))]


def evolution(conn, source, product_id):
    hist = history_for(conn, source, product_id)
    def diff(key):
        vals = [(o["collected_at"], o.get(key)) for o in hist if o.get(key) is not None]
        if len(vals) < 2:
            return {"first": vals[0][1] if vals else None, "last": vals[-1][1] if vals else None, "change": None}
        return {"first": vals[0][1], "last": vals[-1][1], "change": round(vals[-1][1] - vals[0][1], 4)}
    avail = [o["available"] for o in hist if o.get("available") is not None]
    transitions = sum(1 for a, b in zip(avail, avail[1:]) if a != b)
    return {
        "source": source, "product_id": str(product_id), "snapshots": len(hist),
        "first_collected_at": hist[0]["collected_at"] if hist else None,
        "last_collected_at": hist[-1]["collected_at"] if hist else None,
        "data_kinds": sorted({o["data_kind"] for o in hist}),
        "price_cents_brl": diff("price_cents_brl"),
        "commission_cents_brl": diff("commission_cents_brl"),
        "rating": diff("rating"),
        "available_transitions": transitions,
    }


# ------------------------------------------------- premissas e ranking --

def load_assumptions(path):
    """Premissas do operador (estimativas), nunca dados da fonte."""
    if not path:
        return {}
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise ValueError("premissas devem ser um objeto JSON")
    out = {}
    for key, v in raw.items():
        if not isinstance(v, dict):
            raise ValueError(f"premissas inválidas em {key!r}")
        item = {}
        if v.get("expected_views") is not None:
            n = int(v["expected_views"])
            if n <= 0:
                raise ValueError(f"expected_views inválido em {key!r}")
            item["expected_views"] = n
        for f in ("ctr", "cvr", "approval"):
            if v.get(f) is not None:
                item[f] = core.frac(v[f])
        if v.get("production_cost_brl") is not None:
            item["production_cost_cents"] = core.money(v["production_cost_brl"])
        out[key] = item
    return out


def _premises_for(assumptions, key):
    """Mescla default+específica e normaliza custo de produção para centavos.

    Aceita tanto o dict bruto do operador (production_cost_brl) quanto o
    já normalizado por load_assumptions (production_cost_cents).
    """
    prem = {}
    prem.update((assumptions or {}).get("default") or {})
    prem.update((assumptions or {}).get(key) or {})
    if prem.get("production_cost_cents") is None and prem.get("production_cost_brl") is not None:
        prem["production_cost_cents"] = core.money(prem["production_cost_brl"])
    return prem


def effective_commission_cents(obs):
    if obs.get("commission_cents_brl") is not None:
        return obs["commission_cents_brl"]
    if obs.get("commission_percent") is not None and obs.get("price_cents_brl") is not None:
        return round(obs["commission_percent"] * obs["price_cents_brl"])
    return None


def audiovisual_score(obs):
    """Heurística transparente sobre sinais explícitos do payload.

    Não é dado da fonte: é um índice (0-1) com componentes e confiança.
    Campo ausente reduz a confiança, nunca é presumido como presente.
    """
    comps = {}
    weights = {"image": 0.35, "video": 0.25, "rating": 0.20, "reviews": 0.20}
    present_w = 0.0
    score = 0.0
    if obs.get("image_url"):
        comps["image"] = 1.0; score += weights["image"]; present_w += weights["image"]
    else:
        comps["image"] = None
    if obs.get("video_url"):
        comps["video"] = 1.0; score += weights["video"]; present_w += weights["video"]
    else:
        comps["video"] = None
    if obs.get("rating") is not None:
        comps["rating"] = round(obs["rating"] / 5, 4)
        score += weights["rating"] * comps["rating"]; present_w += weights["rating"]
    else:
        comps["rating"] = None
    if obs.get("reviews_count") is not None:
        comps["reviews"] = round(min(1.0, math.log10(1 + obs["reviews_count"]) / 4), 4)
        score += weights["reviews"] * comps["reviews"]; present_w += weights["reviews"]
    else:
        comps["reviews"] = None
    return {
        "score": round(score, 4),
        "confidence": round(present_w, 4),
        "components": comps,
        "strong": bool(score >= 0.6 and (obs.get("image_url") or obs.get("video_url"))),
        "note": "índice heurístico sobre sinais explícitos; não é métrica da fonte",
    }


def rank_observations(observations, assumptions=None, now=None):
    """Ranking econômico sobre as observações mais recentes.

    Esperado/estresse só são calculados com comissão conhecida + premissas
    completas do operador; caso contrário ficam None com motivos.
    """
    assumptions = assumptions or {}
    now = now or datetime.now(timezone.utc)
    ranked = []
    for obs in observations:
        key = f"{obs['source']}:{obs['source_product_id']}"
        prem = _premises_for(assumptions, key)
        commission = effective_commission_cents(obs)
        reasons = []
        if commission is None:
            reasons.append("comissão não informada pela fonte")
        ctr, cvr, approval = prem.get("ctr"), prem.get("cvr"), prem.get("approval")
        views, prod_cost = prem.get("expected_views"), prem.get("production_cost_cents")
        have_premises = None not in (ctr, cvr, approval, views)
        if not have_premises:
            reasons.append("premissas de conversão/views ausentes (estimativa do operador)")
        if prod_cost is None:
            reasons.append("custo de produção ausente (premissa do operador)")
        expected_net = stress_net = expected_profit = None
        revenue = None
        if commission is not None and have_premises:
            clicks = views * ctr
            sales = clicks * cvr * approval
            revenue = sales * commission
            if prod_cost is not None:
                expected_net = round(revenue - prod_cost)
                stress_net = round(revenue * 0.5 - prod_cost)
                expected_profit = expected_net
        collected = _dt(obs["collected_at"], "collected_at")
        fresh = (now - collected).total_seconds() <= 7 * 86400
        if not fresh:
            reasons.append("observação vencida (>7 dias desde a coleta)")
        if obs.get("available") is False:
            reasons.append("fonte indica indisponibilidade")
        if obs.get("demand_signal") is not None and obs["demand_signal"] <= 0:
            reasons.append("demanda sinalizada <= 0 pela fonte")
        eligible = (expected_net is not None and stress_net is not None and stress_net > 0
                    and fresh and obs.get("available") is not False
                    and not (obs.get("demand_signal") is not None and obs["demand_signal"] <= 0))
        audio = audiovisual_score(obs)
        ranked.append({
            "key": key,
            "source": obs["source"], "source_product_id": obs["source_product_id"],
            "name": obs["name"], "product_kind": obs.get("product_kind"),
            "data_kind": obs["data_kind"],
            "price_cents_brl": obs.get("price_cents_brl"),
            "commission_cents_brl": commission,
            "commission_is_estimated_from_percent": bool(
                obs.get("commission_cents_brl") is None and commission is not None),
            "demand_signal": obs.get("demand_signal"),
            "rating": obs.get("rating"), "reviews_count": obs.get("reviews_count"),
            "collected_at": obs["collected_at"], "fresh": fresh,
            "conversion_potential_premises_only": (
                round(ctr * cvr * approval, 8) if have_premises else None),
            "gross_commission_per_sale_cents": commission,
            "expected_net_cents": expected_net,
            "stress_net_cents": stress_net,
            "expected_revenue_cents": (round(revenue) if revenue is not None else None),
            "production_cost_cents": prod_cost,
            "premises_origin": ("operator_assumptions" if prem else None),
            "audiovisual": audio,
            "eligible": eligible,
            "reasons": reasons,
            "observation": obs,
        })
    def sort_key(r):
        stress = r["stress_net_cents"] if r["stress_net_cents"] is not None else -10**18
        expected = r["expected_net_cents"] if r["expected_net_cents"] is not None else -10**18
        gross = r["gross_commission_per_sale_cents"] or -1
        demand = r["demand_signal"] if r["demand_signal"] is not None else -1
        return (0 if r["eligible"] else 1, -stress, -expected, -gross,
                -r["audiovisual"]["score"], -demand, r["key"])
    ranked.sort(key=sort_key)
    for i, r in enumerate(ranked, 1):
        r["position"] = i
        r.pop("observation", None)
    return ranked


def select_top5(ranked):
    """Top 5: dados reais primeiro; demonstração só se não houver reais."""
    real = [r for r in ranked if r["data_kind"] == "real"]
    demo_only = not real
    pool = real if real else list(ranked)
    return {
        "candidates": pool[:5],
        "demo_only": demo_only,
        "excluded_demo_count": 0 if demo_only else len(ranked) - len(real),
        "available_real": len(real),
        "selection_rule": "elegíveis econômicos primeiro; depois estresse, "
                          "comissão/sale, apelo audiovisual e demanda; "
                          "demonstração excluída havendo candidatos reais",
    }


def _brl(cents):
    return None if cents is None else f"R$ {cents / 100:.2f}"


def commercial_brief(obs, ranked_entry=None, assumptions=None):
    """Briefing comercial. Separa fato (fonte), estimativa e lacuna."""
    key = f"{obs['source']}:{obs['source_product_id']}"
    prem = _premises_for(assumptions, key)
    if ranked_entry is None:
        ranked_entry = rank_observations([obs], assumptions)[0]
    audio = ranked_entry["audiovisual"]
    lines = [
        f"# Briefing comercial — {obs['name']}",
        "",
        f"- **Fonte:** {obs['source']} (`{obs['source_product_id']}`)",
        f"- **Proveniência:** {'DADO REAL observado na fonte' if obs['data_kind'] == 'real' else 'DADO DEMONSTRATIVO (não é mercado real)'}",
        f"- **Tipo:** {obs.get('product_kind') or 'não informado pela fonte'}",
        f"- **Coleta:** {obs['collected_at']}"
        + (f" | **Observado na fonte em:** {obs['source_observed_at']}" if obs.get("source_observed_at") else ""),
        "",
        "## Dados observados na fonte",
        "",
    ]
    def field(label, value, fmt=str):
        lines.append(f"- {label}: {fmt(value) if value is not None else 'não informado pela fonte'}")
    field("Preço", obs.get("price_cents_brl"), _brl)
    if obs.get("price_amount") is not None and obs.get("price_cents_brl") is None:
        lines.append(f"- Preço (moeda original): {obs['price_amount']} {obs.get('currency')}")
    if obs.get("commission_cents_brl") is not None:
        field("Comissão fixa", obs["commission_cents_brl"], _brl)
    elif obs.get("commission_percent") is not None:
        lines.append(f"- Comissão percentual informada: {obs['commission_percent'] * 100:.2f}%"
                     f" (equivale a {_brl(ranked_entry['gross_commission_per_sale_cents'])} por venda no preço observado)")
    else:
        lines.append("- Comissão: não informado pela fonte (confirmar no painel oficial do programa)")
    field("Avaliação (0-5)", obs.get("rating"))
    field("Nº de avaliações", obs.get("reviews_count"))
    field("Demanda sinalizada pela fonte", obs.get("demand_signal"))
    lines.append("- Disponibilidade: " + (
        "disponível segundo a fonte" if obs.get("available") is True else
        "indisponível segundo a fonte" if obs.get("available") is False else
        "não informado pela fonte"))
    field("Benefício informado pela fonte", obs.get("benefit"))
    field("URL do produto", obs.get("url"))
    lines.append("- URL de afiliado: " + (obs["affiliate_url"] if obs.get("affiliate_url")
                                          else "não informada (não publique link sem autorização do programa)"))
    lines += ["", "## Estimativas (modelo + premissas do operador — não são dados da fonte)", ""]
    if prem:
        lines.append(f"- Premissas aplicadas: {json.dumps(prem, ensure_ascii=False, sort_keys=True)}")
    else:
        lines.append("- Nenhuma premissa de conversão/custo fornecida.")
    field("Receita esperada", ranked_entry.get("expected_revenue_cents"), _brl)
    field("Lucro líquido esperado", ranked_entry.get("expected_net_cents"), _brl)
    field("Lucro sob estresse (receita -50%)", ranked_entry.get("stress_net_cents"), _brl)
    lines.append(f"- Elegível pelos critérios econômicos/freshness: {'sim' if ranked_entry['eligible'] else 'não'}")
    lines += ["", "## Apelo audiovisual (heurística transparente)", "",
              f"- Score: {audio['score']} (confiança {audio['confidence']}; forte: {'sim' if audio['strong'] else 'não'})",
              f"- Componentes: {json.dumps(audio['components'], ensure_ascii=False)}",
              "",
              "## Lacunas e motivos", ""]
    if ranked_entry.get("reasons"):
        for r in ranked_entry["reasons"]:
            lines.append(f"- {r}")
    else:
        lines.append("- Sem lacunas bloqueantes registradas.")
    lines += ["", "## Próximos passos de verificação", "",
              "- [ ] Confirmar preço, comissão e disponibilidade no painel oficial da fonte/programa.",
              "- [ ] Confirmar URL de afiliado autorizada e regras de divulgação do programa.",
              "- [ ] Confirmar direitos de uso de imagens/vídeo do produto.",
              "- [ ] Substituir premissas de conversão/custo por custo real de produção.",
              "- [ ] Reimportar nova observação e comparar no histórico antes de escalar.",
              ""]
    return "\n".join(lines)


def export_products_csv(observations, assumptions, out_path):
    """Exporta CSV compatível com `affiliate.py import` (Radar existente).

    Produtos sem comissão/benefício/link autorizado ou premissas completas
    são pulados com motivo — nada é preenchido por invenção.
    """
    skipped = []
    rows = []
    for obs in observations:
        ranked = rank_observations([obs], assumptions)[0]
        prem = _premises_for(assumptions, ranked["key"])
        commission = ranked["gross_commission_per_sale_cents"]
        problems = []
        if not obs.get("benefit"):
            problems.append("benefício não informado pela fonte")
        if obs.get("demand_signal") is None:
            problems.append("demanda não informada pela fonte")
        if commission is None:
            problems.append("comissão não informada pela fonte")
        if any(prem.get(f) is None for f in ("ctr", "cvr", "approval", "expected_views")):
            problems.append("premissas de conversão incompletas")
        if prem.get("production_cost_cents") is None:
            problems.append("custo de produção (premissa) ausente")
        mode = "real" if obs["data_kind"] == "real" else "demo"
        if mode == "real" and not obs.get("affiliate_url"):
            problems.append("URL de afiliado autorizada ausente para modo real")
        if problems:
            skipped.append({"key": ranked["key"], "reasons": problems})
            continue
        pid = re.sub(r"[^A-Za-z0-9_-]", "_", f"{obs['source']}-{obs['source_product_id']}")[:80]
        rows.append({
            "id": pid, "name": obs["name"], "platform": obs["source"],
            "source": f"{obs['source']}:{obs['source_product_id']}",
            "observed_at": obs["collected_at"], "benefit": obs["benefit"],
            "affiliate_url": obs.get("affiliate_url") or "" if mode == "real" else "",
            "mode": mode,
            "commission_brl": f"{commission / 100:.2f}",
            "campaign_cost_brl": f"{prem['production_cost_cents'] / 100:.2f}",
            "ctr": prem["ctr"], "cvr": prem["cvr"], "approval": prem["approval"],
            "expected_views": prem["expected_views"],
            "demand_signal": obs["demand_signal"],
        })
    fields = ["id", "name", "platform", "source", "observed_at", "benefit",
              "affiliate_url", "mode", "commission_brl", "campaign_cost_brl",
              "ctr", "cvr", "approval", "expected_views", "demand_signal"]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader(); w.writerows(rows)
    return {"written": len(rows), "skipped": skipped, "path": str(out_path)}


# ------------------------------------------------------------------- CLI --

def _print(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main(argv=None):
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = argparse.ArgumentParser(description="Commercial Intelligence V0.3 — Affiliate Alpha Lab")
    a.add_argument("--db", default="commercial.sqlite", help="banco histórico")
    sub = a.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sources")
    b = sub.add_parser("import"); b.add_argument("file")
    b.add_argument("--source", default=None); b.add_argument("--demo", action="store_true",
                                                            help="força proveniência demonstrativa")
    b = sub.add_parser("fetch"); b.add_argument("source"); b.add_argument("item_id")
    b = sub.add_parser("rank"); b.add_argument("--assumptions", default=None)
    b = sub.add_parser("top5"); b.add_argument("--assumptions", default=None)
    b = sub.add_parser("briefing"); b.add_argument("--out", required=True)
    b.add_argument("--source", default=None); b.add_argument("--id", default=None)
    b.add_argument("--top5", action="store_true"); b.add_argument("--assumptions", default=None)
    b = sub.add_parser("history"); b.add_argument("source"); b.add_argument("id")
    b = sub.add_parser("export-products"); b.add_argument("out_csv")
    b.add_argument("--assumptions", default=None)
    args = a.parse_args(argv)
    try:
        if args.cmd == "sources":
            _print(source_status()); return 0
        conn = history_connect(args.db)
        if args.cmd == "import":
            payload = json.loads(Path(args.file).read_text(encoding="utf-8-sig"))
            source = args.source or infer_source(payload)
            obs, errors = get_adapter(source).parse(payload, demo=args.demo)
            n = save_observations(conn, obs)
            _print({"source": source, "imported": n, "errors": errors,
                    "data_kinds": sorted({o["data_kind"] for o in obs})})
            return 0 if n else 2
        if args.cmd == "fetch":
            adapter = get_adapter(args.source)
            if not isinstance(adapter, MercadoLivreAdapter):
                raise SourceUnavailable(
                    f"{args.source}: fetch ao vivo indisponível sem credenciais autorizadas; "
                    "importe um payload oficial/exportação (comando import).")
            obs = adapter.fetch_item(args.item_id)
            save_observations(conn, [obs])
            _print({"source": args.source, "imported": 1, "product_id": obs["source_product_id"],
                    "data_kind": obs["data_kind"], "collected_at": obs["collected_at"]})
            return 0
        assumptions = load_assumptions(getattr(args, "assumptions", None))
        latest = latest_observations(conn)
        if args.cmd == "rank":
            _print(rank_observations(latest, assumptions)); return 0
        if args.cmd == "top5":
            sel = select_top5(rank_observations(latest, assumptions))
            _print({k: v for k, v in sel.items()}); return 0
        if args.cmd == "history":
            _print(evolution(conn, args.source, args.id)); return 0
        if args.cmd == "export-products":
            _print(export_products_csv(latest, assumptions, args.out_csv)); return 0
        if args.cmd == "briefing":
            out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
            ranked = rank_observations(latest, assumptions)
            by_key = {r["key"]: r for r in ranked}
            written = []
            if args.source and args.id:
                obs = next((o for o in latest if o["source"] == args.source
                            and o["source_product_id"] == str(args.id)), None)
                if obs is None:
                    raise ValueError("produto não encontrado no histórico")
                targets = [(obs, by_key.get(f"{args.source}:{args.id}"))]
            elif args.top5:
                sel = select_top5(ranked)["candidates"]
                targets = [next(o for o in latest
                                if f"{o['source']}:{o['source_product_id']}" == r["key"]) for r in sel]
                targets = [(o, by_key[f"{o['source']}:{o['source_product_id']}"]) for o in targets]
            else:
                targets = [(o, by_key[f"{o['source']}:{o['source_product_id']}"]) for o in latest]
            for obs, entry in targets:
                safe = re.sub(r"[^A-Za-z0-9_-]", "_", f"{obs['source']}-{obs['source_product_id']}")[:80]
                p = out / f"briefing-{safe}.md"
                p.write_text(commercial_brief(obs, entry, assumptions), encoding="utf-8")
                written.append(str(p))
            _print({"written": written}); return 0
    except (ValueError, FileNotFoundError, KeyError, SourceUnavailable, OSError) as exc:
        print(f"Erro: {exc}", file=sys.stderr); return 2


if __name__ == "__main__":
    sys.exit(main())
