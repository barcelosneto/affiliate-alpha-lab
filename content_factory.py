"""Commercial Content Factory (V0.4) — Affiliate Alpha Lab.

Transforma um produto real validado em campanha completa: abordagens,
roteiros (15/30/60 s), mídia (MCP Affiliate Media Studio quando o
custo-zero estiver confirmado; senão, editor local gratuito),
página responsiva rastreável e exportações por canal.

Regras: nada é inventado sobre o produto; sem scraping (URL vira
registro manual, com título opcional via meta tags); a trava
financeira/licenciamento dos provedores de IA é absoluta — se o
provedor não confirmar preço zero, nenhuma ferramenta de geração
é chamada e o fallback é o editor local.
"""

import argparse
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

import affiliate as core
import commercial_intelligence as ci

VERSION = "0.4.0"
DISCLOSURE = "Publicidade. Link de afiliado: posso receber comissão pela compra."
CHANNELS = {
    "youtube_shorts": ("YouTube Shorts", "youtube-shorts"),
    "instagram_reels": ("Instagram Reels", "instagram-reels"),
    "tiktok": ("TikTok", "tiktok"),
    "facebook": ("Facebook (Reels)", "facebook"),
}


def _now():
    return datetime.now(timezone.utc)


def _short(text, limit=140):
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(".,;:") + "."


def _dump(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


# ------------------------------------------------- cadastro/validação --

def register_product(data, *, data_kind=None, collected_at=None):
    """Normaliza um produto informado manualmente (ou por URL).

    Valores presentes e malformados levantam ValueError (o operador
    corrige a entrada); ausentes ficam None e são reportados pela
    validação — nunca preenchidos por presunção.
    """
    if not isinstance(data, dict):
        raise ValueError("produto deve ser um objeto JSON")
    kind = data_kind or data.get("data_kind") or "real"
    if kind not in ci.DATA_KINDS:
        raise ValueError(f"data_kind inválido: {kind!r}")
    ev_in = data.get("evidence") if isinstance(data.get("evidence"), dict) else {}
    evidence = {}
    for field in ("source_url", "reference", "observed_details", "screenshot_ref",
                  "checked_by", "notes"):
        if ev_in.get(field):
            evidence[field] = ev_in[field]
    if evidence.get("source_url"):
        evidence["source_url"] = ci._url(evidence["source_url"])
    price_amount = price_cents = currency = None
    if data.get("price_brl") is not None:
        price_amount, currency, price_cents = ci._price(data["price_brl"], "BRL")
    elif data.get("price") is not None:
        price_amount, currency, price_cents = ci._price(data["price"], data.get("currency"))
    commission_cents, commission_pct, commission_type = ci._commission(data)
    benefit = data.get("benefit")
    if benefit is None and isinstance(data.get("benefits"), list):
        benefit = "; ".join(str(b) for b in data["benefits"] if str(b).strip()) or None
    product_kind = data.get("product_kind") or data.get("kind")
    if product_kind is not None and product_kind not in ci.PRODUCT_KINDS:
        raise ValueError(f"product_kind inválido: {product_kind!r}")
    collected = ci._dt(collected_at or data.get("collected_at") or _now(), "collected_at")
    url = ci._url(data.get("url") or data.get("product_url") or data.get("permalink"))
    return {
        "name": (str(data["name"]).strip() if data.get("name") else None),
        "product_kind": product_kind,
        "source": str(data.get("source") or "manual"),
        "source_product_id": (str(data["source_product_id"]) if data.get("source_product_id")
                               else (str(data["id"]) if data.get("id") else None)),
        "url": url,
        "affiliate_url": ci._url(data.get("affiliate_url")),
        "price_amount": price_amount,
        "currency": currency,
        "price_cents_brl": price_cents,
        "commission_cents_brl": commission_cents,
        "commission_percent": commission_pct,
        "commission_type": commission_type,
        "benefit": (str(benefit).strip() if benefit else None),
        "rating": ci._rating(data.get("rating")),
        "reviews_count": ci._int_ge0(data.get("reviews_count"), "reviews_count"),
        "demand_signal": ci._int_ge0(data.get("demand_signal"), "demand_signal"),
        "available": data.get("available") if isinstance(data.get("available"), bool) else None,
        "image_url": ci._url(data.get("image_url")),
        "video_url": ci._url(data.get("video_url")),
        "evidence": evidence,
        "data_kind": kind,
        "collected_at": collected.isoformat(),
        "manual_input": data,
    }


def validate_product(product, now=None):
    now = now or _now()
    checks = []
    def add(field, status, detail):
        checks.append({"field": field, "status": status, "detail": detail})

    add("name", "pass" if product.get("name") else "fail",
        "nome presente" if product.get("name") else "nome ausente")
    try:
        ok_url = bool(ci._url(product.get("affiliate_url")))
    except Exception:
        ok_url = False
    add("affiliate_url", "pass" if ok_url else "fail",
        "link de afiliado HTTPS válido" if ok_url else "link de afiliado ausente ou não-HTTPS")
    price = product.get("price_cents_brl")
    add("price", "pass" if isinstance(price, int) and price >= 0 else "fail",
        "preço BRL presente" if isinstance(price, int) else "preço BRL ausente")
    commission = ci.effective_commission_cents(product)
    add("commission", "pass" if commission is not None else "fail",
        "comissão informada pela fonte/premissas declaradas" if commission is not None
        else "comissão não informada (confirmar no painel oficial)")
    add("benefit", "pass" if product.get("benefit") else "fail",
        "benefício informado" if product.get("benefit") else "benefício ausente")
    ev = product.get("evidence") or {}
    ev_ok = False
    try:
        ev_ok = bool(ci._url(ev.get("source_url"))) or bool(ev.get("reference") or ev.get("observed_details"))
    except Exception:
        ev_ok = False
    add("evidence", "pass" if ev_ok else "fail",
        "evidência comercial registrada (fonte/referência)" if ev_ok else "sem evidência comercial")
    # Avisos (não bloqueiam cadastro, enfraquecem a campanha)
    def warn(field, present, detail):
        add(field, "pass" if present else "warning", detail if present else detail + " ausente")
    warn("rating", product.get("rating") is not None, "avaliação da fonte")
    warn("reviews_count", product.get("reviews_count") is not None, "nº de avaliações da fonte")
    warn("media", bool(product.get("image_url") or product.get("video_url")), "imagem/vídeo da fonte")
    warn("demand_signal", product.get("demand_signal") is not None, "demanda sinalizada da fonte")
    warn("product_url", bool(product.get("url")), "URL pública do produto")
    try:
        age_days = (now - ci._dt(product["collected_at"], "collected_at")).total_seconds() / 86400
        add("freshness", "pass" if age_days <= 7 else "warning",
            f"coleta com {age_days:.1f} dias" + ("" if age_days <= 7 else " (>7 dias: reobservar)"))
    except Exception:
        add("freshness", "warning", "data de coleta ausente/inválida")
    errors = [c["field"] for c in checks if c["status"] == "fail"]
    warnings = [c["field"] for c in checks if c["status"] == "warning"]
    return {
        "valid": not errors,
        "ready_for_campaign": not errors and product.get("data_kind") == "real",
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
    }


class _MetaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = None
        self.description = None
        self._in_title = False
        self._parts = []
    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self._in_title = True
        if tag == "meta":
            d = dict(attrs)
            key = d.get("property") or d.get("name")
            if key == "og:title" and d.get("content"):
                self.title = d["content"].strip()
            if key in ("og:description", "description") and d.get("content"):
                self.description = d["content"].strip()
    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
            if not self.title:
                self.title = "".join(self._parts).strip() or None
    def handle_data(self, data):
        if self._in_title:
            self._parts.append(data)


def fetch_url_meta(url, opener=None):
    """Lê apenas título/meta tags da página informada (sem extrair preço)."""
    url = ci._url(url)
    req = urllib.request.Request(url, headers={
        "User-Agent": "AffiliateAlphaLab/0.4 (+manual-operator-registration)",
        "Accept": "text/html"})
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=15) as resp:
            raw = resp.read(512 * 1024)
    except urllib.error.HTTPError as exc:
        raise ci.SourceUnavailable(f"HTTP {exc.code} ao abrir a URL informada") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ci.SourceUnavailable(f"falha de rede ao abrir a URL informada: {type(exc).__name__}") from exc
    parser = _MetaParser()
    parser.feed(raw.decode("utf-8", errors="replace"))
    return {"title": parser.title, "description": parser.description}


def register_by_url(url, *, fetch_title=True, opener=None, collected_at=None):
    """Rascunho a partir da URL do operador; completar manualmente o resto."""
    url = ci._url(url)
    data = {"url": url, "source": "manual_url",
            "evidence": {"source_url": url, "reference": "URL informada pelo operador"}}
    if fetch_title:
        meta = fetch_url_meta(url, opener=opener)
        if meta.get("title"):
            data["name"] = meta["title"][:200]
        if meta.get("description"):
            data["evidence"]["observed_details"] = meta["description"][:500]
    return register_product(data, collected_at=collected_at)


# ------------------------------------------------------- abordagens --

def _proof_line(p):
    parts = []
    if p.get("rating") is not None:
        txt = f"Avaliação de {p['rating']:g}/5"
        if p.get("reviews_count") is not None:
            txt += f" com {p['reviews_count']} avaliações"
        parts.append(txt + " na fonte.")
    if p.get("price_cents_brl") is not None:
        day = str(p.get("collected_at", ""))[:10]
        parts.append(f"Preço observado de R$ {p['price_cents_brl'] / 100:.2f} em {day}.")
    if p.get("available") is True:
        parts.append("Disponível na fonte no momento da coleta.")
    return " ".join(parts) if parts else "Consulte fotos, preço atual e condições na página do produto."


def generate_approaches(p):
    if not p.get("benefit"):
        raise ValueError("benefício é obrigatório para gerar abordagens (não inventar)")
    name = p.get("name") or "o produto"
    benefit = _short(p["benefit"], 180)
    proof = _proof_line(p)
    base_prompt = (f"Photorealistic vertical advertising visual of {name}, "
                   f"showing only this verified benefit: {benefit}. "
                   f"Preserve the real product appearance; no invented branding, "
                   f"specs, discounts or endorsements.")
    specs = [
        ("abordagem-1-problema-solucao", "Problema → solução",
         f"Procurando uma solução prática? Conheça {name}.",
         "demonstração do benefício em uso real, luz natural, close-up"),
        ("abordagem-2-detalhe-prova", "Detalhe → prova",
         f"Detalhes que fazem diferença: {benefit}",
         "plano detalhe do produto e do benefício, fundo limpo"),
        ("abordagem-3-chamada-direta", "Chamada direta",
         f"{name} — confira de perto.",
         "hero shot do produto, câmera lenta em aproximação"),
    ]
    ctas = [
        "Confira o link indicado para ver preço e condições.",
        "Veja o preço atual e as condições no link indicado.",
        "Toque no link para conferir preço e disponibilidade.",
    ]
    out = []
    for (aid, angle, hook, visual), cta in zip(specs, ctas):
        out.append({
            "id": aid, "angle": angle,
            "hook": hook,
            "benefit_line": benefit,
            "proof_line": proof,
            "cta": cta,
            "disclosure": DISCLOSURE,
            "narration_core": f"{hook} {benefit} {proof} {cta} {DISCLOSURE}",
            "visual_style": visual,
            "image_prompt": base_prompt,
            "video_prompt": base_prompt + f" Vertical 9:16 video, slow push-in, style: {visual}.",
        })
    return out


def generate_scripts(p, approaches):
    """Roteiros de 15/30/60 s por abordagem, com contagem de palavras-alvo."""
    extras = [
        "Veja as fotos e a descrição completa na página do produto.",
        "O preço pode mudar; confirme o valor atual antes de comprar.",
        "Se fizer sentido para você, use o link indicado.",
        "Confira também a disponibilidade no momento da compra.",
    ]
    results = []
    benefit_short = _short(approaches[0]["benefit_line"], 110) if approaches else ""
    for ap in approaches:
        benefit_short = _short(ap["benefit_line"], 110)
        proof_first = ap["proof_line"].split(". ")[0] + "."
        for duration in (15, 30, 60):
            if duration == 15:
                lines = [ap["hook"], benefit_short, f"{proof_first} {ap['cta']} {DISCLOSURE}"]
            elif duration == 30:
                lines = [ap["hook"], f"Para quem busca: {ap['benefit_line']}",
                         ap["benefit_line"], ap["proof_line"], f"{ap['cta']} {DISCLOSURE}"]
            else:
                lines = [ap["hook"], f"Para quem busca: {ap['benefit_line']}",
                         ap["benefit_line"],
                         f"{ap['proof_line']} {ap['benefit_line']}",
                         "Consulte preço, disponibilidade e condições na loja antes de decidir.",
                         f"{ap['cta']} {DISCLOSURE}"]
            # eSpeak pt-br rende ~1,8 palavras/s na prática (não os 2,75 nominais)
            target_words = int(duration * 1.8)
            cap = {15: 110, 30: 170, 60: 220}[duration]
            idx = 0
            while sum(len(l.split()) for l in lines) < target_words * 0.9 and idx < len(extras) * 3:
                lines[1] = _short(lines[1] + " " + extras[idx % len(extras)], cap)
                idx += 1
            scenes = []
            for i, line in enumerate(lines):
                scenes.append({
                    "index": i + 1,
                    "narration": line,
                    "visual": f"{ap['visual_style']} (cena {i + 1})",
                    "on_screen_text": _short([p.get("name") or "Produto", ap["benefit_line"],
                                              ap["proof_line"], ap["cta"]][min(i, 3)], 80),
                    "prompt": ap["video_prompt"] + f" Scene {i + 1}: {lines[i]}",
                })
            results.append({
                "approach_id": ap["id"], "duration_seconds_target": duration,
                "scenes": scenes,
                "narration": "\n".join(lines),
                "word_count": sum(len(l.split()) for l in lines),
                "disclosure": DISCLOSURE,
            })
    return results


# ------------------------------------------------------------- MCP --

def default_mcp_command():
    plugin = Path.home() / ".codex" / "plugins" / "affiliate-media-studio"
    python = os.environ.get("AFFILIATE_MEDIA_STUDIO_PYTHON") or str(plugin / ".venv" / "Scripts" / "python.exe")
    server = os.environ.get("AFFILIATE_MEDIA_STUDIO_SERVER") or str(plugin / "server.py")
    if Path(python).exists() and Path(server).exists():
        return [python, server]
    return None


class McpStdioClient:
    """Cliente MCP mínimo (JSON-RPC NDJSON) para o servidor existente."""

    def __init__(self, command, timeout=30):
        self.command = list(command)
        self.timeout = timeout
        self._proc = None
        self._q = None
        self._next = 1
        self._started = False
        self._lock = threading.RLock()

    def _reader(self, stream):
        for raw in stream:
            self._q.put(raw.decode("utf-8", errors="replace").strip())
        self._q.put(None)

    def _start(self):
        if self._started:
            return
        self._q = queue.Queue()
        self._proc = subprocess.Popen(self.command, stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        threading.Thread(target=self._reader, args=(self._proc.stdout,), daemon=True).start()
        self._started = True
        self.request("initialize", {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "clientInfo": {"name": "affiliate-alpha-lab", "version": VERSION}})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _send(self, payload):
        try:
            self._proc.stdin.write((json.dumps(payload) + "\n").encode("utf-8"))
            self._proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise ci.SourceUnavailable(f"MCP: servidor encerrado ({type(exc).__name__})") from exc

    def request(self, method, params=None, timeout=None):
        with self._lock:
            if not self._started and method != "initialize":
                self._start()
            rid = self._next; self._next += 1
            self._send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}})
            deadline = time.time() + (timeout or self.timeout)
            while True:
                remain = deadline - time.time()
                if remain <= 0:
                    raise ci.SourceUnavailable(f"MCP: timeout em {method}")
                try:
                    line = self._q.get(timeout=remain)
                except queue.Empty:
                    raise ci.SourceUnavailable(f"MCP: timeout em {method}") from None
                if line is None:
                    raise ci.SourceUnavailable("MCP: servidor encerrou o stream")
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if msg.get("id") != rid:
                    continue  # notificações/progresso
                if "error" in msg:
                    raise ci.SourceUnavailable(f"MCP {method}: erro do servidor ({(msg['error'] or {}).get('code')})")
                return msg.get("result") or {}

    def list_tools(self):
        r = self.request("tools/list")
        return [t.get("name") for t in (r.get("tools") or [])]

    def call_tool(self, name, arguments=None, timeout=None):
        r = self.request("tools/call", {"name": name, "arguments": arguments or {}}, timeout=timeout)
        for key in ("structuredContent", "structured_content"):
            if isinstance(r.get(key), dict):
                return r[key]
        texts = [c.get("text", "") for c in (r.get("content") or []) if isinstance(c, dict)]
        joined = "\n".join(t for t in texts if t)
        if joined:
            try:
                parsed = json.loads(joined)
                return parsed if isinstance(parsed, dict) else {"result": parsed}
            except json.JSONDecodeError:
                return {"text": joined}
        return r if isinstance(r, dict) else {"result": r}

    def close(self):
        if self._proc is not None:
            proc = self._proc
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            for stream in (proc.stdin, proc.stdout):
                try:
                    if stream is not None:
                        stream.close()
                except Exception:
                    pass
            self._proc = None
            self._started = False

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def _copy_generated(src, out_path):
    src, out_path = Path(src), Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if src.resolve() != out_path.resolve():
        shutil.copy2(src, out_path)


def _license_note(provider):
    return ("trial_endpoint_requires_authorization" if provider == "nvidia"
            else "commercial_rights_unverified_check_provider_terms")


class MediaGateway:
    """Única porta para geração por IA. Bloqueado por padrão seguro."""

    def __init__(self, client=None, command=None, timeout=30, poll_attempts=12, poll_interval=5):
        self.client = client
        self.command = command
        self.timeout = timeout
        self.poll_attempts = poll_attempts
        self.poll_interval = poll_interval
        self._owns = client is None and command is not None

    def _ensure_client(self):
        if self.client is None:
            if not self.command:
                raise ci.SourceUnavailable("servidor MCP Affiliate Media Studio não localizado")
            self.client = McpStdioClient(self.command, timeout=self.timeout)
        return self.client

    def _call(self, name, args=None, timeout=None):
        return self._ensure_client().call_tool(name, args or {}, timeout=timeout)

    def status(self):
        if self.client is None and not self.command:
            return {"available": False, "reason": "servidor MCP não localizado", "tools": []}
        try:
            tools = self._ensure_client().list_tools()
            availability = self._call("check_provider_availability")
            costs = {}
            for provider in ("agnes", "nvidia"):
                for media in ("image", "video"):
                    costs[f"{provider}:{media}"] = self._call(
                        "check_generation_cost",
                        {"provider": provider, "media_type": media, "seconds": 4})
            return {"available": True, "tools": tools,
                    "availability": availability, "costs": costs}
        except Exception as exc:
            return {"available": False, "reason": f"{type(exc).__name__}: {exc}", "tools": []}

    def can_generate(self, provider, media_type, seconds=4):
        try:
            avail = self._call("check_provider_availability")
            cost = self._call("check_generation_cost",
                              {"provider": provider, "media_type": media_type, "seconds": seconds})
        except Exception as exc:
            return {"safe": False, "provider": provider, "media_type": media_type,
                    "reason": f"verificação indisponível: {type(exc).__name__}"}
        prov = (avail.get(provider) or {}) if isinstance(avail, dict) else {}
        safe = bool(cost.get("safe_to_generate")) and bool(prov.get("zero_cost_confirmed"))
        return {"safe": safe, "provider": provider, "media_type": media_type,
                "key_configured": bool(prov.get("key_configured")),
                "zero_cost_confirmed": bool(prov.get("zero_cost_confirmed")),
                "cost": cost,
                "reason": "" if safe else "custo zero não confirmado no provedor (trava financeira)"}

    def list_agnes_models(self):
        """GET /v1/models somente-leitura executado pelo processo MCP (TLS truststore)."""
        return self._call("list_agnes_models", {}, timeout=max(self.timeout, 30))

    def generate_image(self, prompt, out_path, provider="agnes", resolution="720_1_1"):
        chk = self.can_generate(provider, "image")
        if not chk["safe"]:
            return {"status": "blocked", "provider": provider, "media_type": "image",
                    "reason": chk["reason"], "check": chk}
        try:
            res = self._call("generate_image", {"prompt": prompt, "provider": provider,
                                                "resolution": resolution}, timeout=max(self.timeout, 240))
        except Exception as exc:
            return {"status": "error", "provider": provider, "detail": type(exc).__name__}
        src = res.get("file")
        if res.get("status") == "blocked" or not src or not Path(src).exists():
            return {"status": "blocked", "provider": provider, "reason": (res.get("reason") or "sem arquivo"), "result": res}
        _copy_generated(src, out_path)
        return {"status": "completed", "provider": provider, "file": str(out_path),
                "source_file": str(src), "license": _license_note(provider)}

    def generate_video(self, prompt, out_path, provider="agnes", seconds=5, resolution="720_16_9", num_frames=25, aspect_ratio="16:9"):
        chk = self.can_generate(provider, "video", seconds=seconds)
        if not chk["safe"]:
            return {"status": "blocked", "provider": provider, "media_type": "video",
                    "reason": chk["reason"], "check": chk}
        try:
            if provider == "agnes":
                if not 4 <= int(seconds) <= 12:
                    return {"status": "blocked", "provider": provider,
                            "reason": "Agnes Video aceita 4-12 s por clipe; divida em cenas"}
                res = self._call("generate_video", {"prompt": prompt, "provider": provider,
                                                    "seconds": int(seconds), "aspect_ratio": aspect_ratio}, timeout=max(self.timeout, 180))
                job = res.get("job_id")
                if res.get("status") == "blocked":
                    return {"status": "blocked", "provider": provider, "reason": res.get("reason") or "sem job_id"}
                if not job:
                    return {"status": "error", "provider": provider,
                            "detail": res.get("detail") or res.get("text") or "sem job_id",
                            "http_status": res.get("http_status"),
                            "retry_after": res.get("retry_after")}
                last = {}
                for _ in range(self.poll_attempts):
                    last = self._call("check_generation_status", {"job_id": job, "provider": provider})
                    if last.get("status") == "completed":
                        break
                    if self.poll_interval:
                        time.sleep(self.poll_interval)
                else:
                    return {"status": "pending", "provider": provider, "job_id": job,
                            "video_id": res.get("video_id"), "task_id": res.get("task_id"),
                            "create_response": res.get("create_response"),
                            "license": _license_note(provider)}
                dl = self._call("download_video", {"job_id": job, "provider": provider,
                                                   "output_filename": Path(out_path).name},
                                timeout=max(self.timeout, 300))
                src = dl.get("file")
                if dl.get("status") != "downloaded" or not src or not Path(src).exists():
                    return {"status": "error", "provider": provider, "detail": "download não concluído"}
            else:
                res = self._call("generate_video", {"prompt": prompt, "provider": provider,
                                                    "seconds": int(seconds), "resolution": resolution,
                                                    "num_frames": int(num_frames)}, timeout=max(self.timeout, 300))
                src = res.get("file")
                if res.get("status") == "blocked" or not src or not Path(src).exists():
                    return {"status": "blocked", "provider": provider, "reason": res.get("reason") or "sem arquivo"}
        except Exception as exc:
            return {"status": "error", "provider": provider, "detail": type(exc).__name__}
        _copy_generated(src, out_path)
        result = {"status": "completed", "provider": provider, "file": str(out_path),
                  "license": _license_note(provider)}
        if provider == "agnes":
            result["job_id"] = job
            result["video_id"] = res.get("video_id")
            result["task_id"] = res.get("task_id")
            result["create_response"] = res.get("create_response")
        return result

    def close(self):
        if self._owns and self.client is not None:
            self.client.close()


# ------------------------------------------------------------- editor --

def _wan():
    from wan_studio import engine
    return engine


def _endcard(path, text, fmt):
    wan = _wan()
    w, h = wan.FORMATS[fmt]
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), "#172638")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w, 12), fill="#49d7cb")
    lines = []
    for chunk in text.split("\n"):
        lines.extend(_wrap(chunk, max(18, w // 24)))
    y = int(h * 0.38)
    for line in lines[:6]:
        d.text((w // 2, y), line, font=wan._fonte(True, 40), fill="white", anchor="mm")
        y += 56
    d.text((w // 2, int(h * 0.72)), DISCLOSURE, font=wan._fonte(False, 22), fill="#aab6c8", anchor="mm")
    im.save(path)


def _wrap(text, width):
    words, lines, cur = str(text).split(), [], ""
    for word in words:
        if len(cur) + len(word) + 1 > width and cur:
            lines.append(cur); cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        lines.append(cur)
    return lines


def _make_voice_chunked(wan_engine, text, dest):
    """Sintetiza em blocos de frases (o eSpeak do motor limita 15 s/trecho)."""
    dest = Path(dest)
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", str(text).strip()) if s.strip()]
    chunks, cur = [], ""
    for s in sentences:
        if cur and len(cur) + 1 + len(s) > 120:
            chunks.append(cur); cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        chunks.append(cur)
    if not chunks:
        chunks = [str(text)]
    parts = []
    for i, chunk in enumerate(chunks):
        part = dest.parent / f"{dest.stem}-parte{i}.wav"
        wan_engine.make_voice(chunk, part)
        parts.append(part)
    if len(parts) == 1:
        shutil.copy2(parts[0], dest)
    else:
        lst = dest.parent / f"{dest.stem}-partes.txt"
        lst.write_text("\n".join(f"file '{p.name}'" for p in parts), encoding="utf-8")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                        "-f", "concat", "-safe", "1", "-i", lst.name,
                        "-c:a", "pcm_s16le", str(dest.name)],
                       cwd=dest.parent, check=True, timeout=120)
    return dest


def render_video(scenes, out_path, *, target_seconds=15, image_path=None,
                 scene_videos=None, fmt="9:16 (Reels / Shorts)",
                 cta_text="Confira o link indicado.", folder=None):
    """Editor local: narração (eSpeak), legendas queimadas, fades entre
    cenas (transição), endcard de CTA e entrega no formato pedido."""
    wan = _wan()
    out_path = Path(out_path)
    folder = Path(folder) if folder else out_path.parent / "editor-work"
    folder.mkdir(parents=True, exist_ok=True)
    norm = []
    for s in scenes:
        if isinstance(s, dict):
            norm.append({"narration": s.get("narration", ""),
                         "visual": s.get("visual") or s.get("on_screen_text") or s.get("prompt", ""),
                         "prompt": s.get("prompt", "")})
        else:
            norm.append({"narration": s[1] if len(s) > 1 else "", "visual": str(s[0]), "prompt": str(s[0])})
    if not norm:
        raise ValueError("nenhuma cena para renderizar")
    if shutil.which("espeak-ng") is None and shutil.which("espeak") is None:
        raise RuntimeError("eSpeak/espeak-ng não encontrado no PATH para a narração.")
    w, h = wan.FORMATS[fmt]
    voices, raw_durs = [], []
    for i, sc in enumerate(norm):
        voice = folder / f"voice{i}.wav" if sc["narration"] else None
        if voice:
            _make_voice_chunked(wan, sc["narration"], voice)
            raw_durs.append(wan.duration(voice))
        else:
            raw_durs.append(3.0)
        voices.append(voice)
    content_target = max(2.0, float(target_seconds) - 2.0)
    total = sum(raw_durs)
    tempo = 1.0
    if total < content_target and total > 0:
        durations = [max(d, d * content_target / total) for d in raw_durs]
    elif total > content_target:
        tempo = min(1.6, total / content_target)
        durations = [d / tempo for d in raw_durs]
    else:
        durations = list(raw_durs)
    clips, captions, offset = [], [], 0.0
    for i, sc in enumerate(norm):
        dur = durations[i]
        src_video = scene_videos[i] if scene_videos and i < len(scene_videos) and scene_videos[i] else None
        vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,"
              f"setsar=1,fps=24,fade=t=in:st=0:d=0.4,fade=t=out:st={max(0.0, dur - 0.4):.3f}:d=0.4")
        af = (f"atempo={tempo:.3f}," if tempo != 1.0 else "") + \
             f"apad,afade=t=in:st=0:d=0.3,afade=t=out:st={max(0.0, dur - 0.3):.3f}:d=0.3"
        final = folder / f"clip{i}.mp4"
        audio = ["-i", voices[i]] if voices[i] else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        if src_video:
            rawdur = wan.duration(src_video)
            vf2 = vf + f",tpad=stop_mode=clone:stop_duration={max(0.0, dur - rawdur):.3f}"
            wan.run("-i", src_video, *audio, "-map", "0:v:0", "-map", "1:a:0",
                    "-vf", vf2, "-af", af, "-t", f"{dur:.3f}", "-c:v", "libx264",
                    "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-ar", "48000", "-ac", "2", final)
        else:
            frame = folder / f"frame{i}.png"
            wan.card_frame(frame, sc["visual"] or sc["narration"], fmt, i + 1,
                           Path(image_path) if image_path else None)
            wan.run("-loop", "1", "-i", frame, *audio, "-map", "0:v:0", "-map", "1:a:0",
                    "-vf", vf, "-af", af, "-t", f"{dur:.3f}", "-r", "24", "-c:v", "libx264",
                    "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-ar", "48000", "-ac", "2", final)
        actual = wan.duration(final)
        clips.append(final)
        if sc["narration"]:
            captions.append(f"{len(captions) + 1}\n{wan.stamp(offset)} --> {wan.stamp(offset + actual)}\n{sc['narration']}\n")
        offset += actual
    # Endcard de chamada para compra
    end_frame = folder / "endcard.png"
    _endcard(end_frame, cta_text, fmt)
    end_voice = folder / "voice-end.wav"
    wan.make_voice(cta_text, end_voice)
    end_clip = folder / "clip-end.mp4"
    wan.run("-loop", "1", "-i", end_frame, "-i", end_voice, "-map", "0:v:0", "-map", "1:a:0",
            "-vf", f"scale={w}:{h},setsar=1,fps=24,fade=t=in:st=0:d=0.4,fade=t=out:st=1.6:d=0.4",
            "-af", "apad,afade=t=in:st=0:d=0.3,afade=t=out:st=1.7:d=0.3",
            "-t", "2.000", "-r", "24", "-c:v", "libx264", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2", end_clip)
    clips.append(end_clip)
    captions.append(f"{len(captions) + 1}\n{wan.stamp(offset)} --> {wan.stamp(offset + wan.duration(end_clip))}\n{cta_text}\n")
    (folder / "concat.txt").write_text(
        "\n".join(f"file '{p.name}'" for p in clips), encoding="utf-8")
    wan.run("-f", "concat", "-safe", "1", "-i", "concat.txt", "-c", "copy", "joined.mp4", cwd=folder)
    srt = folder / "legendas.srt"
    srt.write_text("\n".join(captions), encoding="utf-8")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wan.run("-i", "joined.mp4", "-vf",
            "subtitles=legendas.srt:force_style='FontName=DejaVu Sans,FontSize=16,Outline=2,MarginV=24'",
            "-c:v", "libx264", "-preset", "veryfast", "-c:a", "copy", "-movflags", "+faststart",
            str(out_path.name), cwd=folder) if str(out_path.parent.resolve()) == str(folder.resolve()) else None
    if not out_path.exists():
        # folder de trabalho separado da saída: renderiza para dentro de folder e copia
        tmp_out = folder / out_path.name
        wan.run("-i", "joined.mp4", "-vf",
                "subtitles=legendas.srt:force_style='FontName=DejaVu Sans,FontSize=16,Outline=2,MarginV=24'",
                "-c:v", "libx264", "-preset", "veryfast", "-c:a", "copy", "-movflags", "+faststart",
                tmp_out.name, cwd=folder)
        shutil.copy2(tmp_out, out_path)
    return {"video": str(out_path), "srt": str(srt),
            "duration_seconds": round(wan.duration(out_path), 3),
            "target_seconds": target_seconds, "transition": "fade in/out (0,4 s)",
            "tempo_factor": round(tempo, 3)}


# ------------------------------------------------------------- página --

def tracked_affiliate_url(product, campaign_id):
    raw = product.get("affiliate_url")
    if not raw:
        return None
    parts = urllib.parse.urlsplit(ci._url(raw))
    query = urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
    query = [(k, v) for k, v in query if k != "alpha_campaign"]
    query.append(("alpha_campaign", campaign_id))
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))


def _esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def render_page(product, campaign_id, out_path):
    name = product.get("name") or "Produto"
    tracked = tracked_affiliate_url(product, campaign_id)
    facts = []
    if product.get("price_cents_brl") is not None:
        facts.append(("Preço observado", f"R$ {product['price_cents_brl'] / 100:.2f} em {str(product.get('collected_at', ''))[:10]} na fonte"))
    if product.get("rating") is not None:
        extra = f" ({product['reviews_count']} avaliações)" if product.get("reviews_count") is not None else ""
        facts.append(("Avaliação na fonte", f"{product['rating']:g}/5{extra}"))
    if product.get("available") is not None:
        facts.append(("Disponibilidade na coleta", "disponível" if product["available"] else "indisponível"))
    facts_html = "".join(
        f'<div class="fact"><dt>{_esc(k)}</dt><dd>{_esc(v)}</dd></div>' for k, v in facts)
    img = (f'<img src="{_esc(product["image_url"])}" alt="{_esc(name)}">'
           if product.get("image_url") else "")
    cta = (f'<a class="cta" rel="sponsored nofollow noopener" href="{_esc(tracked)}">Ver detalhes na loja</a>'
           if tracked else "<p>Link de afiliado não informado.</p>")
    html = f"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(name)}</title><style>
body{{font:17px/1.5 system-ui,sans-serif;background:#f3f5f8;color:#172638;margin:0}}
main{{max-width:680px;margin:0 auto;padding:20px}}
.card{{background:#fff;border-radius:16px;padding:26px;margin-top:18px}}
img{{max-width:100%;border-radius:12px}}
.cta{{display:block;text-align:center;background:#172638;color:#fff;padding:16px;border-radius:10px;text-decoration:none;font-weight:700;margin:18px 0}}
.facts{{display:grid;grid-template-columns:1fr 1fr;gap:10px}}
.fact{{background:#eef2f7;border-radius:10px;padding:12px}}
dt{{font-weight:700}} dd{{margin:4px 0 0}}
small{{color:#596777}} .disc{{background:#fff7e6;border:1px solid #ead9ae;border-radius:10px;padding:12px}}
@media(max-width:560px){{.facts{{grid-template-columns:1fr}} main{{padding:10px}}}}
</style></head><body><main>
<p class="disc"><small>{_esc(DISCLOSURE)}</small></p>
<div class="card"><h1>{_esc(name)}</h1>{img}
<p>{_esc(product.get('benefit') or '')}</p>
<dl class="facts">{facts_html}</dl>
{cta}
<p><small>Preço e disponibilidade podem mudar: confirme na loja antes de comprar. Campanha: {_esc(campaign_id)}</small></p>
</div></main></body></html>
"""
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(html, encoding="utf-8")
    return str(out_path)


# ----------------------------------------------------------- exports --

def _hashtags(product):
    stop = {"de", "da", "do", "para", "com", "e", "o", "a", "em", "no", "na", "seu", "sua", "um", "uma"}
    text = f"{product.get('name') or ''} {product.get('benefit') or ''} {product.get('product_kind') or ''}"
    tags, seen = [], set()
    for tok in re.findall(r"[A-Za-zÀ-ÿ0-9]+", text):
        slug = unicodedata.normalize("NFKD", tok.lower()).encode("ascii", "ignore").decode()
        if slug and slug not in stop and slug not in seen and len(slug) >= 3:
            seen.add(slug); tags.append("#" + slug)
        if len(tags) >= 6:
            break
    return tags or ["#afiliado"]


def export_channels(campaign_dir, master_video, product, campaign_id):
    campaign_dir = Path(campaign_dir)
    exports = campaign_dir / "exports"
    tracked = tracked_affiliate_url(product, campaign_id) or ""
    duration = None
    if master_video and Path(master_video).exists():
        try:
            duration = round(_wan().duration(master_video), 3)
        except Exception:
            duration = None
    results = []
    for key, (label, folder_name) in CHANNELS.items():
        dest = exports / folder_name
        dest.mkdir(parents=True, exist_ok=True)
        video_name = None
        if master_video and Path(master_video).exists():
            video_name = f"video-{campaign_id}.mp4"
            shutil.copy2(master_video, dest / video_name)
        caption = "\n".join([
            str(product.get("name") or "Produto"),
            str(product.get("benefit") or ""),
            _proof_line(product),
            tracked,
            DISCLOSURE,
            " ".join(_hashtags(product)),
        ]).strip()
        (dest / "copy.txt").write_text(caption + "\n", encoding="utf-8")
        (dest / "specs.txt").write_text(
            f"Canal: {label}\nFormato: 9:16 (vertical)\nVídeo: {video_name or 'não renderizado'}\n"
            f"Duração (s): {duration}\nPublicação: manual (revisar direitos de mídia antes de postar)\n",
            encoding="utf-8")
        results.append({"channel": key, "label": label, "dir": str(dest),
                        "video": video_name, "copy": "copy.txt", "duration_seconds": duration})
    return results


# ------------------------------------------------------------ factory --

def campaign_id_for(product):
    day = str(product.get("collected_at") or _now().isoformat())[:10].replace("-", "")
    slug = re.sub(r"[^a-z0-9]+", "-", f"{product.get('source') or 'manual'}-"
                  f"{product.get('source_product_id') or product.get('name') or 'produto'}".lower()).strip("-")[:40]
    digest = hashlib.sha256(f"{product.get('source')}:{product.get('source_product_id')}:"
                            f"{product.get('name')}".encode("utf-8")).hexdigest()[:6]
    return f"camp-{day}-{slug}-{digest}"[:80]


def create_campaign(product, out_root, *, media_gateway=None, render=True,
                    durations=(15, 30, 60), ai_provider="agnes", use_ai=True, now=None):
    """Cria a pasta da campanha. Produto inválido (bloqueante) não vira campanha."""
    validation = validate_product(product, now=now)
    if not validation["valid"]:
        raise ValueError("produto inválido para campanha: " + ", ".join(validation["errors"]))
    cid = campaign_id_for(product)
    root = Path(out_root) / cid
    if root.exists():
        raise ValueError(f"campanha já existe: {root}")
    root.mkdir(parents=True)
    approaches = generate_approaches(product)
    scripts = generate_scripts(product, approaches)
    _dump(root / "product.json", product)
    _dump(root / "validation.json", validation)
    _dump(root / "approaches.json", approaches)
    _dump(root / "scripts.json", scripts)
    hero = approaches[0]
    # Roteiros legíveis
    scripts_dir = root / "scripts"; scripts_dir.mkdir()
    for s in scripts:
        md = [f"# {s['approach_id']} — {s['duration_seconds_target']}s (alvo)",
              f"Palavras: {s['word_count']}", ""]
        for sc in s["scenes"]:
            md += [f"## Cena {sc['index']}", f"- Visual: {sc['visual']}",
                   f"- Na tela: {sc['on_screen_text']}", f"- Narração: {sc['narration']}", ""]
        (scripts_dir / f"{s['approach_id']}-{s['duration_seconds_target']}s.md").write_text(
            "\n".join(md), encoding="utf-8")
    media_dir = root / "media"; media_dir.mkdir()
    gateway = media_gateway
    owns_gateway = False
    if gateway is None and use_ai:
        gateway = MediaGateway(command=default_mcp_command())
        owns_gateway = True
    media_status = []
    blockers, warnings = [], []
    if product.get("data_kind") == "demo":
        blockers.append("produto demonstrativo (não é um produto real de divulgação)")
    poster_path = None
    if use_ai and gateway is not None:
        poster_path = media_dir / "poster-hero.png"
        res = gateway.generate_image(hero["image_prompt"], poster_path, provider=ai_provider)
        media_status.append({"asset": "poster-hero", "kind": "image", **res})
        if res.get("status") != "completed":
            poster_path = None
            warnings.append(f"imagem por IA não gerada ({res.get('status')}): {res.get('reason') or res.get('detail') or ''}".strip())
    if poster_path is None:
        poster_path = media_dir / "poster-hero-local.png"
        _wan().card_frame(poster_path, f"{product.get('name')}: {product.get('benefit')}", "9:16 (Reels / Shorts)", 1)
        media_status.append({"asset": "poster-hero", "kind": "image", "status": "local_card",
                             "provider": "local_editor", "license": "free_local_generation"})
    videos = {}
    if render:
        hero_scripts = [s for s in scripts if s["approach_id"] == hero["id"] and s["duration_seconds_target"] in durations]
        for s in hero_scripts:
            dur = s["duration_seconds_target"]
            out_video = media_dir / f"video-{hero['id']}-{dur}s.mp4"
            ai_clips = None
            if use_ai and gateway is not None:
                chk = gateway.can_generate(ai_provider, "video", seconds=8)
                if chk["safe"]:
                    ai_clips = []
                    for sc in s["scenes"]:
                        clip = media_dir / f"ai-{dur}s-scene{sc['index']}.mp4"
                        r = gateway.generate_video(sc["prompt"], clip, provider=ai_provider, seconds=8)
                        media_status.append({"asset": f"ai-video-{dur}s-s{sc['index']}", **r})
                        ai_clips.append(clip if r.get("status") == "completed" else None)
                    if not all(ai_clips):
                        ai_clips = None
                        warnings.append("clipes de IA incompletos; usando editor local")
                else:
                    media_status.append({"asset": f"video-{dur}s", "kind": "video", "status": "blocked",
                                         "provider": ai_provider, "reason": chk["reason"]})
                    warnings.append(f"vídeo por IA bloqueado ({dur}s): {chk['reason']}")
            rendered = render_video(s["scenes"], out_video, target_seconds=dur,
                                    image_path=poster_path if ai_clips is None else None,
                                    scene_videos=ai_clips,
                                    cta_text=hero["cta"], folder=media_dir / f"work-{dur}s")
            videos[dur] = rendered
            media_status.append({"asset": f"video-{dur}s", "kind": "video",
                                 "status": "completed",
                                 "source": "ai_clips+editor" if ai_clips else "local_editor",
                                 "file": str(out_video),
                                 "duration_seconds": rendered["duration_seconds"]})
    else:
        blockers.append("vídeos não renderizados (--no-render)")
    page_path = render_page(product, cid, root / "page" / "index.html")
    master = None
    for pref in (30, 15, 60):
        candidate = media_dir / f"video-{hero['id']}-{pref}s.mp4"
        if candidate.exists():
            master = candidate; break
    exports = export_channels(root, master, product, cid)
    tracking = {
        "campaign_id": cid,
        "affiliate_url_tracked": tracked_affiliate_url(product, cid),
        "page": str(page_path),
        "events": {
            "note": "IDs únicos por evento, sem reutilizar; conciliar com o extrato oficial. "
                    "Exemplos para o Analytics existente (troque o --db):",
            "view": f"python affiliate.py --db <db> event {cid}-v1 {cid} view",
            "click": f"python affiliate.py --db <db> event {cid}-c1 {cid} click",
            "approved_commission": f"python affiliate.py --db <db> event {cid}-s1 {cid} approved_commission <valor_brl>",
            "cost": f"python affiliate.py --db <db> event {cid}-k1 {cid} cost <valor_brl>",
        },
    }
    readiness = {"ready": not blockers, "blockers": blockers, "warnings": warnings}
    manifest = {
        "version": VERSION, "campaign_id": cid, "created_at": _now().isoformat(),
        "product": {"name": product.get("name"), "source": product.get("source"),
                    "source_product_id": product.get("source_product_id"),
                    "data_kind": product.get("data_kind"),
                    "price_cents_brl": product.get("price_cents_brl"),
                    "commission_cents_brl": product.get("commission_cents_brl"),
                    "commission_percent": product.get("commission_percent")},
        "validation": validation,
        "approaches": [{"id": a["id"], "angle": a["angle"]} for a in approaches],
        "hero_approach": hero["id"],
        "scripts": [{"approach_id": s["approach_id"], "duration_seconds_target": s["duration_seconds_target"],
                     "word_count": s["word_count"],
                     "file": f"scripts/{s['approach_id']}-{s['duration_seconds_target']}s.md"}
                    for s in scripts],
        "media": media_status,
        "videos_rendered": {str(k): v["duration_seconds"] for k, v in videos.items()},
        "page": page_path,
        "exports": exports,
        "tracking": tracking,
        "readiness": readiness,
    }
    _dump(root / "manifest.json", manifest)
    (root / "campaign.md").write_text(
        f"# Campanha {cid}\n\nProduto: {product.get('name')} ({product.get('data_kind')})\n"
        f"Pronta para divulgação: {'sim' if readiness['ready'] else 'não'}\n"
        + "".join(f"- Bloqueio: {b}\n" for b in blockers)
        + "".join(f"- Aviso: {w}\n" for w in warnings)
        + "\n## Arquivos\n- manifest.json (detalhes, mídia, tracking)\n"
          "- approaches.json / scripts/ (3 abordagens × 15/30/60 s)\n"
          "- page/index.html (página responsiva rastreável)\n"
          "- media/ (pôster e vídeos)\n"
          "- exports/{youtube-shorts,instagram-reels,tiktok,facebook}/ (copy.txt + vídeo)\n"
          "\n## Publicação\nManual, canal a canal, após revisar direitos de mídia e o link de afiliado.\n",
        encoding="utf-8")
    if owns_gateway:
        gateway.close()
    manifest["campaign_dir"] = str(root)
    return manifest


# ------------------------------------------------------------------- CLI --

def _print(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def main(argv=None):
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = argparse.ArgumentParser(description="Commercial Content Factory V0.4")
    sub = a.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("register-url"); b.add_argument("url"); b.add_argument("--out", required=True)
    b.add_argument("--no-title-fetch", action="store_true")
    b = sub.add_parser("import-manual"); b.add_argument("file"); b.add_argument("--out", required=True)
    b = sub.add_parser("validate"); b.add_argument("file")
    b = sub.add_parser("approaches"); b.add_argument("file")
    sub.add_parser("media-status")
    b = sub.add_parser("create"); b.add_argument("file"); b.add_argument("--out", required=True)
    b.add_argument("--durations", default="15,30,60")
    b.add_argument("--no-render", action="store_true")
    b.add_argument("--ai-provider", default="agnes", choices=["agnes", "nvidia"])
    b.add_argument("--no-ai", action="store_true")
    args = a.parse_args(argv)
    try:
        if args.cmd == "register-url":
            p = register_by_url(args.url, fetch_title=not args.no_title_fetch)
            _dump(args.out, p)
            _print({"written": args.out, "validation": validate_product(p)}); return 0
        if args.cmd == "import-manual":
            raw = _load(args.file)
            p = register_product(raw.get("product", raw) if isinstance(raw, dict) else raw)
            _dump(args.out, p)
            _print({"written": args.out, "validation": validate_product(p)}); return 0
        if args.cmd == "validate":
            raw = _load(args.file)
            p = raw if raw.get("price_cents_brl") is not None or raw.get("evidence") is not None else register_product(raw.get("product", raw))
            _print(validate_product(p)); return 0
        if args.cmd == "approaches":
            raw = _load(args.file)
            p = raw if raw.get("price_cents_brl") is not None else register_product(raw.get("product", raw))
            apps = generate_approaches(p)
            scripts = generate_scripts(p, apps)
            _print({"approaches": apps,
                    "scripts_summary": [{"approach_id": s["approach_id"],
                                         "duration": s["duration_seconds_target"],
                                         "word_count": s["word_count"],
                                         "scenes": len(s["scenes"])} for s in scripts]})
            return 0
        if args.cmd == "media-status":
            gw = MediaGateway(command=default_mcp_command())
            st = gw.status()
            _print(st)
            return 0 if st.get("available") else 2
        if args.cmd == "create":
            raw = _load(args.file)
            p = raw if raw.get("price_cents_brl") is not None or "manual_input" in raw else register_product(raw.get("product", raw))
            durations = tuple(int(x) for x in args.durations.split(",") if x.strip())
            manifest = create_campaign(p, args.out, render=not args.no_render,
                                       durations=durations, ai_provider=args.ai_provider,
                                       use_ai=not args.no_ai)
            _print({"campaign_id": manifest["campaign_id"], "campaign_dir": manifest["campaign_dir"],
                    "readiness": manifest["readiness"], "videos_rendered": manifest["videos_rendered"]})
            return 0
    except (ValueError, FileNotFoundError, KeyError, ci.SourceUnavailable, RuntimeError, OSError) as exc:
        print(f"Erro: {exc}", file=sys.stderr); return 2


if __name__ == "__main__":
    sys.exit(main())
