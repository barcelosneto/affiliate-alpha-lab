"""Serviço do Affiliate Radar (Desktop V0.5) — lógica pura, sem GUI.

Liga a interface às funções reais existentes:
- commercial_intelligence (fontes, adapters, histórico SQLite, ranking);
- affiliate (Radar em CSV/SQLite do núcleo).
Nenhum dado é inventado: observações demonstrativas são separadas das reais.
"""

import csv
import json
import re
import sys
import tempfile
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import affiliate as core  # noqa: E402
import commercial_intelligence as ci  # noqa: E402

try:  # HTTPS usando a loja de certificados do Windows (processo da GUI)
    import truststore

    truststore.inject_into_ssl()
except Exception:
    pass

FILTER_SOURCES = ["amazon", "mercadolivre", "shopee", "hotmart", "kiwify"]


class RadarService:
    def __init__(self, commercial_db=None, core_db=None, selection_path=None, root=None):
        self.root = Path(root) if root else ROOT
        self.commercial_db = Path(commercial_db) if commercial_db else self.root / "commercial.sqlite"
        self.core_db = Path(core_db) if core_db else self.root / "affiliate.sqlite"
        self.selection_path = Path(selection_path) if selection_path else self.root / "commercial_selection.json"
        self.conn = ci.history_connect(self.commercial_db)

    def close(self):
        self.conn.close()

    # ------------------------------------------------- config. Amazon --
    @property
    def config_path(self):
        return self.root / "affiliate_config.json"

    def get_amazon_tag(self):
        if not self.config_path.exists():
            return None
        try:
            data = json.loads(self.config_path.read_text(encoding="utf-8"))
            tag = str(data.get("amazon_partner_tag") or "").strip()
            return tag or None
        except Exception:
            return None

    def set_amazon_tag(self, tag):
        tag = (tag or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{2,78}-20", tag):
            raise ValueError("Partner Tag inválido: esperado o formato da sua conta (ex.: nome-20).")
        current = {}
        if self.config_path.exists():
            try:
                current = json.loads(self.config_path.read_text(encoding="utf-8"))
            except Exception:
                current = {}
        current["amazon_partner_tag"] = tag
        self.config_path.write_text(json.dumps(current, indent=2), encoding="utf-8")
        return tag

    @staticmethod
    def build_amazon_link(url, tag):
        parts = urllib.parse.urlsplit(url)
        if parts.scheme != "https" or not (parts.hostname or "").endswith("amazon.com.br"):
            raise ValueError("URL da Amazon inválida para gerar link de afiliado.")
        query = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True) if k != "tag"]
        query.append(("tag", tag))
        return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))

    def amazon_affiliate_link(self, source, product_id):
        if source != "amazon":
            raise ValueError("Geração de link automático disponível apenas para produtos Amazon.")
        tag = self.get_amazon_tag()
        if not tag:
            raise ValueError("Partner Tag da Amazon não configurado (veja Conexões das plataformas).")
        obs = next((o for o in self.latest()
                    if o["source"] == "amazon" and o["source_product_id"] == str(product_id)), None)
        if obs is None:
            raise ValueError("Produto Amazon não encontrado no histórico comercial.")
        base = obs.get("url") or f"https://www.amazon.com.br/dp/{obs['source_product_id']}"
        return self.build_amazon_link(base, tag)

    # ---------------------------------------------------------- fontes --
    def sources_status(self):
        return ci.source_status()

    def source_labels(self):
        return {s: ci.SOURCE_META[s]["label"] for s in FILTER_SOURCES}

    # ------------------------------------------------------- listagem --
    def latest(self):
        return ci.latest_observations(self.conn)

    def list_products(self, filters=None):
        f = filters or {}
        source = f.get("source")
        kind = f.get("product_kind")
        data_kind = f.get("data_kind")
        query = (f.get("query") or "").strip().lower()
        out = []
        for o in self.latest():
            if source and o["source"] != source:
                continue
            if kind and o.get("product_kind") != kind:
                continue
            if data_kind and o["data_kind"] != data_kind:
                continue
            if query and query not in f"{o['name']} {o['source_product_id']}".lower():
                continue
            if f.get("min_price_cents") is not None and (
                    o.get("price_cents_brl") is None or o["price_cents_brl"] < f["min_price_cents"]):
                continue
            if f.get("max_price_cents") is not None and (
                    o.get("price_cents_brl") is None or o["price_cents_brl"] > f["max_price_cents"]):
                continue
            if f.get("min_demand") is not None and (
                    o.get("demand_signal") is None or o["demand_signal"] < f["min_demand"]):
                continue
            if f.get("min_commission_cents") is not None:
                eff = ci.effective_commission_cents(o)
                if eff is None or eff < f["min_commission_cents"]:
                    continue
            out.append(o)
        tag = self.get_amazon_tag()
        if tag:
            for o in out:
                if o["source"] == "amazon":
                    base = o.get("url") or f"https://www.amazon.com.br/dp/{o['source_product_id']}"
                    try:
                        o["affiliate_url_generated"] = self.build_amazon_link(base, tag)
                    except Exception:
                        pass
        return out

    # ------------------------------------------------------- dashboard --
    def dashboard(self):
        latest = self.latest()
        real = [o for o in latest if o["data_kind"] == "real"]
        demo = [o for o in latest if o["data_kind"] != "real"]
        by_source = {}
        for o in latest:
            slot = by_source.setdefault(o["source"], {"real": 0, "demo": 0})
            slot["real" if o["data_kind"] == "real" else "demo"] += 1
        commissions = [(ci.effective_commission_cents(o), o) for o in real]
        commissions = [(c, o) for c, o in commissions if c is not None]
        best = max(commissions, key=lambda t: t[0]) if commissions else None
        assumptions = self._load_assumptions()
        ranked_real = [r for r in ci.rank_observations(real, assumptions) if r["eligible"]]
        return {
            "real_count": len(real),
            "demo_count": len(demo),
            "total_latest": len(latest),
            "by_source": by_source,
            "configured_sources": sum(1 for s in ci.source_status() if s["configured"]),
            "sources_total": len(ci.SOURCE_META),
            "best_commission_cents": best[0] if best else None,
            "best_commission_product": best[1]["name"] if best else None,
            "last_collected_at": max((o["collected_at"] for o in latest), default=None),
            "eligible_real_count": len(ranked_real),
            "assumptions_file_used": bool(assumptions),
            "core_campaigns": self._core_count("campaigns"),
            "core_events": self._core_count("events"),
        }

    def _core_count(self, table):
        if not self.core_db.exists():
            return 0
        try:
            conn = core.connect(self.core_db)
            try:
                return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            finally:
                conn.close()
        except Exception:
            return 0

    def _load_assumptions(self):
        path = self.root / "premissas.json"
        if path.exists():
            try:
                return ci.load_assumptions(path)
            except Exception:
                return {}
        return {}

    # -------------------------------------------------------- histórico --
    def history(self, source, product_id):
        return ci.history_for(self.conn, source, str(product_id))

    def evolution(self, source, product_id):
        return ci.evolution(self.conn, source, str(product_id))

    # -------------------------------------------------------- importações --
    def import_json_payload(self, path, source=None, data_kind=None):
        payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        return self.import_payload_object(payload, source=source, data_kind=data_kind)

    def import_payload_object(self, payload, source=None, data_kind=None):
        src = source or ci.infer_source(payload)
        obs, errors = ci.get_adapter(src).parse(payload, data_kind=data_kind or "real")
        n = ci.save_observations(self.conn, obs)
        return {"source": src, "imported": n, "errors": errors,
                "data_kinds": sorted({o["data_kind"] for o in obs})}

    def import_csv_text(self, content):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as fh:
            fh.write(content)
            tmp = fh.name
        try:
            return self.import_csv_core(tmp)
        finally:
            Path(tmp).unlink(missing_ok=True)

    def import_csv_core(self, path):
        conn = core.connect(self.core_db)
        try:
            return core.load_products(conn, path)
        finally:
            conn.close()

    def fetch_ml_item(self, item_id):
        obs = ci.MercadoLivreAdapter().fetch_item(str(item_id).strip())
        ci.save_observations(self.conn, [obs])
        return obs

    def search_marketplace(self, source, query, limit=20):
        """Busca ao vivo por termo. Hoje só o ML tem endpoint oficial utilizável aqui."""
        source = (source or "mercadolivre").lower()
        if source == "mercadolivre":
            return ci.MercadoLivreAdapter().search_products(query, limit=limit)
        label = ci.SOURCE_META.get(source, {}).get("label", source)
        raise ci.SourceUnavailable(
            f"{label}: busca ao vivo requer credenciais oficiais configuradas "
            f"(veja Conexões). Use Importar JSON/manual enquanto isso.")

    def save_search_results(self, observations):
        items = [o for o in observations if o.get("source_product_id")]
        return ci.save_observations(self.conn, items)

    def register_manual(self, form):
        name = (form.get("name") or "").strip()
        if not name:
            raise ValueError("O nome do produto é obrigatório.")
        source = form.get("source") or "mercadolivre"
        if source not in ci.SOURCE_META:
            raise ValueError(f"Fonte inválida: {source}")
        payload = {
            "id": (form.get("source_product_id") or "").strip() or None,
            "name": name,
            "product_kind": form.get("product_kind") or None,
            "benefit": (form.get("benefit") or "").strip() or None,
            "url": (form.get("url") or "").strip() or None,
            "affiliate_url": (form.get("affiliate_url") or "").strip() or None,
            "rating": form.get("rating"),
            "reviews_count": form.get("reviews_count"),
            "demand_signal": form.get("demand_signal"),
            "available": form.get("available"),
            "image_url": (form.get("image_url") or "").strip() or None,
        }
        if form.get("price_brl") is not None:
            payload["price_brl"] = form["price_brl"]
        if form.get("commission_brl") is not None:
            payload["commission_brl"] = form["commission_brl"]
        if form.get("commission_percent") is not None:
            payload["commission_percent"] = form["commission_percent"]
        if not payload["id"]:
            raise ValueError("O ID do produto na fonte é obrigatório para o cadastro manual.")
        kind = form.get("data_kind") or "real"
        if kind not in ci.DATA_KINDS:
            raise ValueError(f"Classificação inválida: {kind}")
        obs, errors = ci.get_adapter(source).parse(
            {"products": [payload]}, data_kind=kind)
        if errors or not obs:
            raise ValueError("Não foi possível cadastrar: " + ("; ".join(errors) or "payload inválido"))
        if source == "amazon" and not obs[0].get("affiliate_url"):
            tag = self.get_amazon_tag()
            if tag:
                base = obs[0].get("url") or f"https://www.amazon.com.br/dp/{payload['id']}"
                try:
                    obs[0]["affiliate_url"] = self.build_amazon_link(base, tag)
                except Exception:
                    pass
        ci.save_observations(self.conn, obs)
        return obs[0]

    def set_commission(self, source, product_id, *, commission_brl=None,
                       commission_percent=None, evidence=None):
        """Grava nova snapshot do produto com a comissão informada pelo operador.

        Exatamente um dos valores é obrigatório. Percentual pode vir em pontos
        percentuais (ex.: 10 = 10%) ou fração (0.10). Nada é presumido: sem
        valor, nada é salvo.
        """
        if (commission_brl is None) == (commission_percent is None):
            raise ValueError("Informe exatamente um valor: comissão fixa (R$) ou percentual (%).")
        obs = next((o for o in self.latest()
                    if o["source"] == source and o["source_product_id"] == str(product_id)), None)
        if obs is None:
            raise ValueError("Produto não encontrado no histórico comercial.")
        updated = dict(obs)
        if commission_brl is not None:
            updated["commission_cents_brl"] = ci._money_cents(commission_brl)
            updated["commission_percent"] = None
            updated["commission_type"] = "fixed_brl"
        else:
            updated["commission_cents_brl"] = None
            updated["commission_percent"] = ci._percent_fraction(commission_percent)
            updated["commission_type"] = "percent"
        updated["commission_evidence"] = (evidence or "").strip() or None
        from datetime import datetime, timezone
        updated["collected_at"] = datetime.now(timezone.utc).isoformat()
        ci.save_observations(self.conn, [updated])
        return updated

    # -------------------------------------------------------- exportação --
    def export_csv(self, observations, out_path):
        fields = ["source", "source_product_id", "name", "product_kind", "data_kind",
                  "price_cents_brl", "commission_cents_brl", "commission_percent",
                  "rating", "reviews_count", "demand_signal", "available", "url",
                  "affiliate_url", "collected_at"]
        with open(out_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            for o in observations:
                writer.writerow({k: o.get(k) for k in fields})
        return len(observations)

    def export_json(self, observations, out_path):
        Path(out_path).write_text(
            json.dumps(observations, ensure_ascii=False, indent=2), encoding="utf-8")
        return len(observations)

    # ------------------------------------------------- inteligência --
    def send_to_intelligence(self, keys):
        if not keys:
            raise ValueError("Selecione ao menos um produto na lista.")
        latest = {(o["source"], o["source_product_id"]): o for o in self.latest()}
        items = []
        for source, pid in keys:
            o = latest.get((source, str(pid)))
            if o:
                items.append({"source": source, "source_product_id": str(pid),
                              "name": o["name"], "data_kind": o["data_kind"]})
        if not items:
            raise ValueError("Nenhum produto selecionado foi encontrado no histórico.")
        data = {"sent_at": datetime.now(timezone.utc).isoformat(),
                "module": "commercial_intelligence", "items": items}
        self.selection_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"count": len(items), "path": str(self.selection_path)}

    def ranking_preview(self):
        assumptions = self._load_assumptions()
        ranked = ci.rank_observations(self.latest(), assumptions)
        sel = ci.select_top5(ranked)
        return {"candidates": sel["candidates"], "demo_only": sel["demo_only"],
                "assumptions_file_used": bool(assumptions)}

    # --------------------------------------------------- Intelligence --
    @property
    def assumptions_path(self):
        return self.root / "premissas.json"

    def load_premises_raw(self):
        """Premissas brutas do arquivo (para preencher o formulário da GUI)."""
        if not self.assumptions_path.exists():
            return {}
        try:
            data = json.loads(self.assumptions_path.read_text(encoding="utf-8-sig"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def save_premises(self, default_values):
        """Grava premissas globais (estimativas do operador), preservando chaves por produto."""
        current = self.load_premises_raw()
        cleaned = {k: v for k, v in (default_values or {}).items() if v is not None}
        if cleaned:
            current["default"] = cleaned
        else:
            current.pop("default", None)
        # Valida via o carregador oficial antes de gravar (CTR/CVR/aprovação/custo/views).
        tmp = self.root / ".premissas.tmp.json"
        tmp.write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            normalized = ci.load_assumptions(tmp)
        finally:
            tmp.unlink(missing_ok=True)
        self.assumptions_path.write_text(
            json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
        return normalized

    def intelligence_ranking(self, assumptions=None, include_demo=True):
        """Ranking econômico completo sobre os produtos mais recentes."""
        if assumptions is None:
            assumptions = self._load_assumptions()
        ranked = ci.rank_observations(self.latest(), assumptions)
        if not include_demo:
            ranked = [r for r in ranked if r["data_kind"] == "real"]
            for i, r in enumerate(ranked, 1):
                r["position"] = i
        return ranked

    def intelligence_top5(self, assumptions=None):
        ranked = self.intelligence_ranking(assumptions, include_demo=True)
        return ci.select_top5(ranked)

    def brief_for(self, source, product_id, assumptions=None):
        obs = next((o for o in self.latest()
                    if o["source"] == source and o["source_product_id"] == str(product_id)), None)
        if obs is None:
            raise ValueError("Produto não encontrado no histórico comercial.")
        if assumptions is None:
            assumptions = self._load_assumptions()
        entry = ci.rank_observations([obs], assumptions)[0]
        return ci.commercial_brief(obs, entry, assumptions)
