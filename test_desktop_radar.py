"""Testes do Desktop V0.5 (serviço do Radar + smoke da GUI)."""

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import commercial_intelligence as ci
from desktop_app.radar_service import RadarService

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)


def ml(pid, price=100.0, **over):
    item = {"id": pid, "title": f"Produto {pid}", "price": price, "currency_id": "BRL",
            "available_quantity": 5, "permalink": f"https://example.com/{pid}"}
    item.update(over)
    return item


class TestRadarService(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.svc = RadarService(commercial_db=root / "c.sqlite", core_db=root / "core.sqlite",
                                selection_path=root / "sel.json", root=root)
        self.addCleanup(self.svc.close)
        real = ci.get_adapter("mercadolivre").parse(
            {"products": [ml("R1", 200.0, commission_brl=20, demand_signal=50, rating=4.5),
                          ml("R2", 50.0, commission_brl=5, demand_signal=5)]},
            collected_at=NOW)[0]
        demo = ci.get_adapter("mercadolivre").parse(
            {"products": [ml("D1", 999.0, commission_brl=99)]},
            data_kind="demo", collected_at=NOW)[0]
        ci.save_observations(self.svc.conn, real + demo)

    def test_dashboard_separa_real_de_demo(self):
        d = self.svc.dashboard()
        self.assertEqual(d["real_count"], 2)
        self.assertEqual(d["demo_count"], 1)
        self.assertEqual(d["best_commission_cents"], 2000)
        self.assertEqual(d["by_source"]["mercadolivre"], {"real": 2, "demo": 1})

    def test_filtros(self):
        self.assertEqual(len(self.svc.list_products({"source": "shopee"})), 0)
        self.assertEqual(len(self.svc.list_products({"min_price_cents": 10000})), 2)  # 200 e 999
        self.assertEqual(len(self.svc.list_products({"min_demand": 10})), 1)
        self.assertEqual(len(self.svc.list_products({"query": "r2"})), 1)
        self.assertEqual(len(self.svc.list_products({"data_kind": "demo"})), 1)
        self.assertEqual(len(self.svc.list_products({"min_commission_cents": 1000})), 2)  # 20 e 99

    def test_historico_e_evolucao(self):
        obs = ci.get_adapter("mercadolivre").parse(
            {"products": [ml("R1", 220.0, commission_brl=22)]}, collected_at=NOW + timedelta(days=1))[0]
        ci.save_observations(self.svc.conn, obs)
        hist = self.svc.history("mercadolivre", "R1")
        self.assertEqual(len(hist), 2)
        evo = self.svc.evolution("mercadolivre", "R1")
        self.assertEqual(evo["price_cents_brl"]["change"], 2000)
        self.assertEqual(evo["commission_cents_brl"]["change"], 200)

    def test_cadastro_manual(self):
        o = self.svc.register_manual({
            "source": "hotmart", "source_product_id": "H1", "name": "Curso Manual",
            "product_kind": "digital", "price_brl": 197.0, "commission_percent": 50,
            "benefit": "Benefício informado", "rating": 4.8, "demand_signal": 30,
            "available": True, "data_kind": "real"})
        self.assertEqual(o["product_kind"], "digital")
        self.assertEqual(o["price_cents_brl"], 19700)
        self.assertIn(o, self.svc.list_products({"query": "Curso Manual"}))

    def test_import_json_e_exportacao(self):
        payload = Path(self.tmp.name) / "in.json"
        payload.write_text(json.dumps(
            {"source": "kiwify", "data_kind": "demo",
             "products": [{"id": "k1", "name": "Ebook", "price_cents": 5000}]}), encoding="utf-8")
        r = self.svc.import_json_payload(payload)
        self.assertEqual(r["imported"], 1)
        out = Path(self.tmp.name) / "out.csv"
        rows = self.svc.list_products({"data_kind": "demo"})
        self.assertEqual(self.svc.export_csv(rows, out), 2)
        self.assertIn("source_product_id", out.read_text(encoding="utf-8").splitlines()[0])

    def test_premissas_e_ranking_intelligence(self):
        prem = {"expected_views": 10000, "ctr": 0.02, "cvr": 0.05,
                "approval": 0.8, "production_cost_brl": 30}
        saved = self.svc.save_premises(prem)
        self.assertEqual(saved["default"]["production_cost_cents"], 3000)
        self.assertTrue(self.svc.assumptions_path.exists())
        ranked = self.svc.intelligence_ranking()
        r1 = next(r for r in ranked if r["source_product_id"] == "R1")
        # R1: comissão R$ 20, vendas=8 -> receita R$ 160, estresse R$ 80-30 = R$ 50
        self.assertEqual(r1["expected_net_cents"], 13000)
        self.assertEqual(r1["stress_net_cents"], 5000)
        self.assertTrue(r1["eligible"])
        texto = self.svc.brief_for("mercadolivre", "R1")
        self.assertIn("Briefing comercial", texto)
        self.assertIn("Estimativas", texto)

    def test_informar_comissao_fixa_e_percentual(self):
        upd = self.svc.set_commission("mercadolivre", "R1", commission_brl=25.0,
                                      evidence="Painel do programa 2026-12-09")
        self.assertEqual(upd["commission_cents_brl"], 2500)
        self.assertEqual(upd["commission_evidence"], "Painel do programa 2026-12-09")
        self.assertEqual(len(self.svc.history("mercadolivre", "R1")), 2)
        latest = self.svc.list_products({"query": "R1"})[0]
        self.assertEqual(latest["commission_cents_brl"], 2500)
        upd2 = self.svc.set_commission("mercadolivre", "R1", commission_percent=10)
        self.assertEqual(upd2["commission_percent"], 0.1)
        with self.assertRaises(ValueError):
            self.svc.set_commission("mercadolieve", "R1", commission_brl=1) if False else \
                self.svc.set_commission("mercadolivre", "R1", commission_brl=1, commission_percent=5)

    def test_amazon_tag_gera_link_de_afiliado(self):
        self.assertIsNone(self.svc.get_amazon_tag())
        with self.assertRaises(ValueError):
            self.svc.set_amazon_tag("sem formato")
        self.assertEqual(self.svc.set_amazon_tag("minhaloja-20"), "minhaloja-20")
        self.svc.register_manual({
            "source": "amazon", "source_product_id": "B0TAG001", "name": "Prod Amazon Tag",
            "product_kind": "physical", "price_brl": 100.0, "benefit": "Benefício",
            "url": "https://www.amazon.com.br/dp/B0TAG001?tag=outro-20", "available": True})
        rows = self.svc.list_products({"query": "Prod Amazon Tag"})
        self.assertEqual(len(rows), 1)
        self.assertIn("tag=minhaloja-20", rows[0]["affiliate_url_generated"])
        self.assertNotIn("outro-20", rows[0]["affiliate_url_generated"])
        link = self.svc.amazon_affiliate_link("amazon", "B0TAG001")
        self.assertEqual(link, rows[0]["affiliate_url_generated"])

    def test_busca_ml_parseia_vendidos_e_salva(self):
        from unittest.mock import patch
        payload = {"results": [ml("S1", 300.0, sold_quantity=1500, rating=4.7, reviews_count=88),
                               ml("S2", 100.0, sold_quantity=20)]}
        with patch.object(ci, "_fetch_json", return_value=payload):
            rows = self.svc.search_marketplace("mercadolivre", "cafeteira espresso", limit=5)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["sold_quantity"], 1500)
        self.assertEqual(rows[0]["image_url"], "https://example.com/S1.jpg") if rows[0].get("image_url") else None
        n = self.svc.save_search_results(rows)
        self.assertEqual(n, 2)
        saved = self.svc.list_products({"query": "S1"})
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["sold_quantity"], 1500)

    def test_busca_fonte_sem_credenciais_bloqueia(self):
        with self.assertRaises(ci.SourceUnavailable):
            self.svc.search_marketplace("amazon", "qualquer")

    def test_enviar_ao_intelligence_e_ranking(self):
        r = self.svc.send_to_intelligence([("mercadolivre", "R1")])
        self.assertEqual(r["count"], 1)
        sel = json.loads(Path(r["path"]).read_text(encoding="utf-8"))
        self.assertEqual(sel["items"][0]["source_product_id"], "R1")
        prev = self.svc.ranking_preview()
        self.assertEqual(len(prev["candidates"]), 2)  # só os 2 reais; demo excluído
        self.assertFalse(prev["demo_only"])  # há reais; demo excluído do Top
        self.assertTrue(all(c["data_kind"] == "real" for c in prev["candidates"]))


class TestGuiSmoke(unittest.TestCase):
    def test_app_constroi_sem_erros(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception as exc:
            self.skipTest(f"Tk indisponível neste ambiente: {exc}")
        svc = None
        try:
            root.withdraw()
            with tempfile.TemporaryDirectory() as td:
                svc = RadarService(commercial_db=Path(td) / "c.sqlite",
                                   core_db=Path(td) / "core.sqlite",
                                   selection_path=Path(td) / "sel.json", root=Path(td))
                try:
                    from desktop_app.main import App
                    app = App(service=svc)
                    self.assertEqual(len(app._frames), 7)
                    self.assertIn("radar", app._frames)
                    self.assertIn("intelligence", app._frames)
                    app.show("intelligence")
                    app.update_idletasks()
                    self.assertTrue(hasattr(app, "_intel_tree"))
                    self.assertIn("Produtos ranqueados", app._intel_summary.cget("text"))
                    app.destroy()
                finally:
                    svc.close(); svc = None
        finally:
            if svc is not None:
                svc.close()
            try:
                root.destroy()
            except Exception:
                pass


class TestBotaoAtualizarPainel(unittest.TestCase):
    def test_atualizar_painel_reflete_banco_e_confirma(self):
        try:
            import tkinter as tk
            root = tk.Tk()
        except Exception as exc:
            self.skipTest(f"Tk indisponível neste ambiente: {exc}")
        svc = None
        try:
            root.withdraw()
            with tempfile.TemporaryDirectory() as td:
                db = Path(td) / "c.sqlite"
                svc = RadarService(commercial_db=db, core_db=Path(td) / "core.sqlite",
                                   selection_path=Path(td) / "sel.json", root=Path(td))
                from desktop_app.main import App
                app = App(service=svc)
                self.assertEqual(app._card_real[1].cget("text"), "0")
                other = RadarService(commercial_db=db, core_db=Path(td) / "core.sqlite",
                                     selection_path=Path(td) / "sel.json", root=Path(td))
                other.register_manual({"source": "mercadolivre", "source_product_id": "MLB-UPD-1",
                                       "name": "Produto Atualização", "price_brl": 100.0,
                                       "commission_brl": 10.0, "benefit": "Teste", "available": True})
                other.close()
                def find(w, text):
                    try:
                        if str(w.cget("text")) == text:
                            return w
                    except Exception:
                        pass
                    for ch in w.winfo_children():
                        r = find(ch, text)
                        if r is not None:
                            return r
                    return None
                btn = find(app, "Atualizar painel")
                self.assertIsNotNone(btn)
                btn.invoke()
                app.update_idletasks()
                self.assertEqual(app._card_real[1].cget("text"), "1")
                self.assertTrue(str(app._status.cget("text")).startswith("Painel atualizado"))
                app.destroy()
                svc.close(); svc = None
        finally:
            if svc is not None:
                svc.close()
            try:
                root.destroy()
            except Exception:
                pass


if __name__ == "__main__":
    unittest.main()
