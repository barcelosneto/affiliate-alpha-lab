"""Testes da Commercial Intelligence V0.3 (stdlib unittest)."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import affiliate as core
import commercial_intelligence as ci

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parent
PREMISSA = {"expected_views": 10000, "ctr": 0.02, "cvr": 0.05,
            "approval": 0.8, "production_cost_brl": 30}


def ml_item(pid="MLB1", **over):
    item = {
        "id": pid, "title": "Produto Real de Teste", "price": 249.9,
        "currency_id": "BRL", "available_quantity": 12,
        "permalink": "https://www.mercadolivre.com.br/p/MLB1",
        "thumbnail": "https://example.com/img.jpg",
    }
    item.update(over)
    return item


def parse_um(source, payload, **kw):
    kw.setdefault("collected_at", NOW)
    obs, errors = ci.get_adapter(source).parse(payload, **kw)
    assert errors == [], errors
    assert len(obs) == 1
    return obs[0]


class TestAdapters(unittest.TestCase):
    def test_amazon_demo_sem_comissao_inventada(self):
        payload = {"data_kind": "demo", "source": "amazon", "products": [{
            "ASIN": "B000DEMO01",
            "ItemInfo": {"Title": {"DisplayValue": "Produto A"},
                         "Features": {"DisplayValue": "Benefício A"}},
            "Offers": {"Listings": [{"Price": {"Amount": 199.9, "Currency": "BRL"},
                                     "Availability": {"Message": "In Stock"}}]},
            "DetailPageURL": "https://www.amazon.com.br/dp/B000DEMO01",
            "Images": {"Primary": {"Large": {"URL": "https://example.com/a.jpg"}}},
            "rating": 4.5, "reviews_count": 1200, "demand_signal": 80,
        }]}
        o = parse_um("amazon", payload)
        self.assertEqual(o["data_kind"], "demo")
        self.assertEqual(o["price_cents_brl"], 19990)
        self.assertIsNone(o["commission_cents_brl"])  # PA-API não informa: não inventar
        self.assertIsNone(o["commission_percent"])
        self.assertTrue(o["available"])
        self.assertEqual(o["benefit"], "Benefício A")
        self.assertEqual(o["product_kind"], "physical")

    def test_mercadolivre_real(self):
        o = parse_um("mercadolivre", ml_item())
        self.assertEqual(o["data_kind"], "real")
        self.assertEqual(o["price_cents_brl"], 24990)
        self.assertEqual(o["currency"], "BRL")
        self.assertTrue(o["available"])
        self.assertIsNone(o["commission_cents_brl"])
        self.assertEqual(o["collected_at"], NOW.isoformat())

    def test_hotmart_e_kiwify_digitais_com_comissao(self):
        h = parse_um("hotmart", {"id": "h1", "name": "Curso H",
                                 "price": {"value": 497.0, "currency": "BRL"},
                                 "commission": {"percentage": 50}})
        self.assertEqual(h["product_kind"], "digital")
        self.assertEqual(h["commission_percent"], 0.5)
        self.assertEqual(ci.effective_commission_cents(h), 24850)
        k = parse_um("kiwify", {"id": "k1", "name": "Ebook K", "price_cents": 9700,
                                "commission_percent": 40, "status": "active"})
        self.assertEqual(k["product_kind"], "digital")
        self.assertEqual(k["price_cents_brl"], 9700)
        self.assertEqual(k["commission_percent"], 0.4)
        self.assertTrue(k["available"])

    def test_shopee(self):
        o = parse_um("shopee", {"item_id": 42, "item_name": "Produto S",
                                "price_info": {"current_price": 89.9, "currency": "BRL",
                                               "stock_info": {"current_stock": 40}},
                                "rating_star": 4.8, "total_review": 5000,
                                "image_url": "https://example.com/s.jpg",
                                "video_url": "https://example.com/s.mp4"})
        self.assertEqual(o["price_cents_brl"], 8990)
        self.assertEqual(o["rating"], 4.8)
        self.assertEqual(o["reviews_count"], 5000)
        self.assertTrue(o["available"])

    def test_imagem_vem_de_thumbnail_ou_cover(self):
        o = parse_um("mercadolivre", ml_item("IMG1", thumbnail="https://example.com/thumb.jpg"))
        self.assertEqual(o["image_url"], "https://example.com/thumb.jpg")
        h = parse_um("hotmart", {"id": "h-img", "name": "Curso Img",
                                 "price": {"value": 100.0, "currency": "BRL"},
                                 "cover_image": "https://example.com/cover.jpg"})
        self.assertEqual(h["image_url"], "https://example.com/cover.jpg")

    def test_invalidos_pulados_e_ausentes_sao_none(self):
        payload = {"products": [
            ml_item("BAD1", price=-5),
            ml_item("BAD2", permalink="http://example.com/x"),
            ml_item("BAD3", rating=9),
            {"id": "OK1", "title": "Só id e título"},
        ]}
        obs, errors = ci.get_adapter("mercadolivre").parse(payload, collected_at=NOW)
        self.assertEqual([o["source_product_id"] for o in obs], ["OK1"])
        self.assertEqual(len(errors), 3)
        self.assertIsNone(obs[0]["price_cents_brl"])
        self.assertIsNone(obs[0]["rating"])
        self.assertIsNone(obs[0]["commission_cents_brl"])
        self.assertIsNone(obs[0]["available"])


class TestSources(unittest.TestCase):
    def test_status_cinco_fontes_sem_valores(self):
        fake = {"AMAZON_ACCESS_KEY_ID": "VALORFAKE1", "AMAZON_SECRET_ACCESS_KEY": "VALORFAKE2",
                "AMAZON_CREDENTIAL_VERSION": "VALORFAKE4", "AMAZON_PARTNER_TAG": "VALORFAKE3"}
        with patch.dict(os.environ, fake):
            st = ci.source_status()
        self.assertEqual([s["source"] for s in st],
                         ["amazon", "mercadolivre", "shopee", "hotmart", "kiwify"])
        self.assertTrue(next(s for s in st if s["source"] == "amazon")["configured"])
        self.assertTrue(next(s for s in st if s["source"] == "mercadolivre")["configured"])
        blob = json.dumps(st)
        for v in fake.values():
            self.assertNotIn(v, blob)


class TestRanking(unittest.TestCase):
    def test_economia_com_premissas(self):
        o = parse_um("mercadolivre", ml_item(commission_brl=10))
        r = ci.rank_observations([o], {"default": dict(PREMISSA)}, now=NOW)[0]
        # vendas=10000*.02*.05*.8=8; receita=8*R$10=R$80; custo=R$30
        self.assertEqual(r["expected_revenue_cents"], 8000)
        self.assertEqual(r["expected_net_cents"], 5000)
        self.assertEqual(r["stress_net_cents"], 1000)
        self.assertTrue(r["eligible"])
        self.assertAlmostEqual(r["conversion_potential_premises_only"], 0.0008)

    def test_sem_premissas_ou_comissao_nao_inventa(self):
        o = parse_um("mercadolivre", ml_item())
        r = ci.rank_observations([o], {}, now=NOW)[0]
        self.assertIsNone(r["expected_net_cents"])
        self.assertIsNone(r["stress_net_cents"])
        self.assertFalse(r["eligible"])
        self.assertTrue(any("comissão" in x for x in r["reasons"]))
        self.assertTrue(any("premissas" in x for x in r["reasons"]))

    def test_dado_vencido(self):
        o = parse_um("mercadolivre", ml_item(commission_brl=10),
                     collected_at=NOW - timedelta(days=30))
        r = ci.rank_observations([o], {"default": dict(PREMISSA)}, now=NOW)[0]
        self.assertFalse(r["fresh"])
        self.assertFalse(r["eligible"])

    def test_apelo_audiovisual(self):
        forte = parse_um("mercadolivre", ml_item(
            rating=4.5, reviews_count=1200, video_url="https://example.com/v.mp4"))
        a = ci.audiovisual_score(forte)
        self.assertAlmostEqual(a["score"], 0.934, places=3)
        self.assertTrue(a["strong"])
        fraco = ci.audiovisual_score(parse_um("mercadolivre", {"id": "X1", "title": "Min"}))
        self.assertEqual(fraco["score"], 0.0)
        self.assertEqual(fraco["confidence"], 0.0)
        self.assertFalse(fraco["strong"])

    def test_top5_exclui_demo_havendo_reais(self):
        real = parse_um("mercadolivre", ml_item("REAL1", commission_brl=10))
        demos = ci.get_adapter("mercadolivre").parse(
            {"products": [ml_item("DEMO1"), ml_item("DEMO2")]},
            data_kind="demo", collected_at=NOW)[0]
        ranked = ci.rank_observations([demos[0], real, demos[1]],
                                      {"default": dict(PREMISSA)}, now=NOW)
        sel = ci.select_top5(ranked)
        self.assertFalse(sel["demo_only"])
        self.assertEqual(sel["excluded_demo_count"], 2)
        self.assertEqual([c["key"] for c in sel["candidates"]], ["mercadolivre:REAL1"])
        sel_demo = ci.select_top5([r for r in ranked if r["data_kind"] == "demo"])
        self.assertTrue(sel_demo["demo_only"])

    def test_top5_maximo_cinco_e_ordenado(self):
        items = [ml_item(f"MLB{i}", price=100, commission_brl=i, demand_signal=i)
                 for i in range(1, 8)]
        obs = ci.get_adapter("mercadolivre").parse({"products": items}, collected_at=NOW)[0]
        sel = ci.select_top5(ci.rank_observations(obs, {"default": dict(PREMISSA)}, now=NOW))
        self.assertEqual(len(sel["candidates"]), 5)
        self.assertEqual(sel["candidates"][0]["source_product_id"], "MLB7")


class TestBriefingHistoricoExport(unittest.TestCase):
    def test_briefing_separa_fato_estimativa_lacuna(self):
        o = parse_um("mercadolivre", ml_item())
        texto = ci.commercial_brief(o, assumptions={"default": dict(PREMISSA)})
        self.assertIn("DADO REAL observado na fonte", texto)
        self.assertIn("não informado pela fonte", texto)
        self.assertIn("Comissão: não informado pela fonte", texto)
        self.assertIn("Estimativas (modelo + premissas do operador", texto)
        self.assertIn("Premissas aplicadas", texto)
        self.assertIn("Lacunas e motivos", texto)
        self.assertNotIn("garantia", texto.lower())

    def test_historico_e_evolucao(self):
        with tempfile.TemporaryDirectory() as td:
            conn = ci.history_connect(Path(td) / "h.sqlite")
            t1 = parse_um("mercadolivre", ml_item(price=100, commission_brl=10, rating=4.0),
                          collected_at=NOW - timedelta(days=8))
            t2 = parse_um("mercadolivre", ml_item(price=120, commission_brl=12, rating=4.5,
                                                  available_quantity=0))
            ci.save_observations(conn, [t1, t2])
            ev = ci.evolution(conn, "mercadolivre", "MLB1")
            self.assertEqual(ev["snapshots"], 2)
            self.assertEqual(ev["price_cents_brl"]["change"], 2000)
            self.assertEqual(ev["commission_cents_brl"]["change"], 200)
            self.assertEqual(ev["available_transitions"], 1)
            self.assertEqual(ci.latest_observations(conn)[0]["price_cents_brl"], 12000)
            conn.close()

    def test_export_para_radar_existente(self):
        bom = parse_um("mercadolivre", ml_item(
            "MLB1", commission_brl=10, benefit="Benefício informado", demand_signal=60,
            affiliate_url="https://example.com/afiliado-ml1"))
        ruim = parse_um("mercadolivre", ml_item("MLB2"))
        with tempfile.TemporaryDirectory() as td:
            saida = Path(td) / "produtos.csv"
            res = ci.export_products_csv([bom, ruim], {"default": dict(PREMISSA)}, saida)
            self.assertEqual(res["written"], 1)
            self.assertEqual(res["skipped"][0]["key"], "mercadolivre:MLB2")
            conn = core.connect(":memory:")
            self.assertEqual(core.load_products(conn, saida), 1)
            ranqueado = core.rank(conn)
            self.assertTrue(ranqueado[0]["eligible"])
            conn.close()


class _Resp:
    def __init__(self, data):
        self._data = data
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
    def read(self):
        return self._data


class TestFetchECli(unittest.TestCase):
    def test_ml_token_fallback_credential_manager(self):
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(ci, "_cred_read", return_value="tokdo-cofre") as cred:
            self.assertEqual(ci._ml_token(), "tokdo-cofre")
            cred.assert_called_once_with("AffiliateAlphaLab/mercadolivre-token")
        with patch.dict(os.environ, {"MERCADOLIBRE_ACCESS_TOKEN": "tok-env"}, clear=True):
            self.assertEqual(ci._ml_token(), "tok-env")

    def test_fetch_mercadolivre_mock(self):
        capturado = {}
        def fake_open(req, timeout=0, **kwargs):
            capturado["url"] = req.full_url
            capturado["auth"] = req.get_header("Authorization")
            return _Resp(json.dumps(ml_item("MLB123")).encode("utf-8"))
        with patch.dict(os.environ, {"MERCADOLIBRE_ACCESS_TOKEN": ""}), \
                patch.object(ci, "_cred_read", return_value=None), \
                patch.object(ci.urllib.request, "urlopen", fake_open):
            o = ci.get_adapter("mercadolivre").fetch_item("MLB123", collected_at=NOW)
        self.assertEqual(capturado["url"], "https://api.mercadolibre.com/items/MLB123")
        self.assertIsNone(capturado["auth"])
        self.assertEqual(o["data_kind"], "real")
        self.assertEqual(o["price_cents_brl"], 24990)

    def test_fetch_outras_fontes_bloqueado(self):
        for source in ("amazon", "shopee", "hotmart", "kiwify"):
            with self.assertRaises(ci.SourceUnavailable):
                ci.get_adapter(source).fetch("x")

    def test_cli_fluxo_demo(self):
        with tempfile.TemporaryDirectory() as td:
            db = str(Path(td) / "c.sqlite")
            def run(*args):
                return subprocess.run(
                    [sys.executable, "commercial_intelligence.py", "--db", db, *args],
                    cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=120)
            r = run("import", "examples/commercial_demo/mercadolivre_demo.json")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout)["imported"], 1)
            r = run("top5")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(json.loads(r.stdout)["demo_only"])
            outdir = Path(td) / "briefs"
            r = run("briefing", "--top5", "--out", str(outdir))
            self.assertEqual(r.returncode, 0, r.stderr)
            briefs = list(outdir.glob("*.md"))
            self.assertEqual(len(briefs), 1)
            self.assertIn("DEMONSTRATIVO", briefs[0].read_text(encoding="utf-8"))
            r = run("history", "mercadolivre", "MLB-DEMO-1")
            self.assertEqual(json.loads(r.stdout)["snapshots"], 1)


if __name__ == "__main__":
    unittest.main()
