"""Testes de integração HTTP do app web (V0.6) — servidor em porta efêmera."""

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from desktop_app.radar_service import RadarService
from web_app.server import create_server


class TestWebApp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        db, core_db, sel = root / "c.sqlite", root / "core.sqlite", root / "sel.json"
        def factory():
            return RadarService(commercial_db=db, core_db=core_db, selection_path=sel, root=root)
        self.base = None
        self.server = create_server("127.0.0.1", 0, service_factory=factory)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, path, method="GET", body=None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                       headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8")
            exc.close()
            return exc.code, body

    def test_health_e_index(self):
        code, body = self.call("/api/health")
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["ok"])
        code, html = self.call("/")
        self.assertEqual(code, 200)
        self.assertIn("Affiliate Radar", html)

    def test_cadastro_lista_e_persistencia(self):
        form = {"source": "hotmart", "source_product_id": "H-WEB-1", "name": "Curso Web",
                "product_kind": "digital", "price_brl": 197.0, "commission_percent": 50,
                "benefit": "Benefício informado", "rating": 4.8, "demand_signal": 30,
                "available": True, "data_kind": "real"}
        code, body = self.call("/api/products/manual", "POST", {"form": form})
        self.assertEqual(code, 201, body)
        code, body = self.call("/api/products?source=hotmart")
        rows = json.loads(body)
        self.assertEqual(len(rows), 1, body)
        self.assertEqual(rows[0]["price_cents_brl"], 19700)
        code, body = self.call("/api/dashboard")
        dash = json.loads(body)
        self.assertEqual(dash["real_count"], 1)

    def test_informar_comissao_pela_api(self):
        form = {"source": "amazon", "source_product_id": "B0WEB1", "name": "Prod Comissão",
                "product_kind": "physical", "price_brl": 100.0, "benefit": "Benefício",
                "available": True, "data_kind": "real"}
        code, _ = self.call("/api/products/manual", "POST", {"form": form})
        self.assertEqual(code, 201)
        code, body = self.call("/api/products/commission", "POST",
                               {"source": "amazon", "product_id": "B0WEB1",
                                "commission_percent": 10, "evidence": "painel 2026-12-09"})
        self.assertEqual(code, 201, body)
        upd = json.loads(body)
        self.assertEqual(upd["commission_percent"], 0.1)
        code, body = self.call("/api/dashboard")
        self.assertEqual(json.loads(body)["best_commission_cents"], 1000)

    def test_premissas_e_ranking_pela_api(self):
        form = {"source": "mercadolivre", "source_product_id": "MLB-WEB-1", "name": "Prod Ranking",
                "product_kind": "physical", "price_brl": 200.0, "commission_brl": 20.0,
                "benefit": "Benefício", "demand_signal": 50, "available": True, "data_kind": "real"}
        self.call("/api/products/manual", "POST", {"form": form})
        code, body = self.call("/api/intelligence/premissas", "POST",
                               {"default": {"expected_views": 10000, "ctr": 0.02, "cvr": 0.05,
                                            "approval": 0.8, "production_cost_brl": 30}})
        self.assertEqual(code, 200, body)
        code, body = self.call("/api/intelligence/ranking")
        ranked = json.loads(body)
        r1 = next(r for r in ranked if r["source_product_id"] == "MLB-WEB-1")
        self.assertEqual(r1["stress_net_cents"], 5000)
        self.assertTrue(r1["eligible"])
        code, body = self.call("/api/intelligence/brief", "POST",
                               {"source": "mercadolivre", "product_id": "MLB-WEB-1"})
        self.assertEqual(code, 200, body)
        self.assertIn("Briefing comercial", json.loads(body)["markdown"])

    def test_busca_fonte_sem_credencial_retorna_erro_claro(self):
        code, body = self.call("/api/products/search", "POST",
                               {"source": "amazon", "query": "cafeteira"})
        self.assertEqual(code, 502)
        self.assertIn("credenciais", json.loads(body)["error"])

    def test_amazon_tag_e_link_gerado(self):
        code, body = self.call("/api/config/amazon-tag", "POST", {"tag": "minhaloja-20"})
        self.assertEqual(code, 200, body)
        form = {"source": "amazon", "source_product_id": "B0WEBTAG", "name": "Prod Tag Web",
                "product_kind": "physical", "price_brl": 50.0, "benefit": "Benefício",
                "url": "https://www.amazon.com.br/dp/B0WEBTAG", "available": True}
        code, _ = self.call("/api/products/manual", "POST", {"form": form})
        self.assertEqual(code, 201)
        code, body = self.call("/api/products?source=amazon")
        rows = json.loads(body)
        self.assertEqual(len(rows), 1)
        self.assertIn("tag=minhaloja-20", rows[0]["affiliate_url"])
        code, body = self.call("/api/products/amazon-link", "POST",
                               {"source": "amazon", "product_id": "B0WEBTAG"})
        self.assertEqual(code, 200, body)
        self.assertIn("tag=minhaloja-20", json.loads(body)["affiliate_url"])

    def test_sources_sem_valores(self):
        code, body = self.call("/api/sources")
        self.assertEqual(code, 200)
        rows = json.loads(body)
        self.assertEqual([r["source"] for r in rows],
                         ["amazon", "mercadolivre", "shopee", "hotmart", "kiwify"])


if __name__ == "__main__":
    unittest.main()
