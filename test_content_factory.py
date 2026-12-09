"""Testes da Commercial Content Factory V0.4 (stdlib unittest)."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import content_factory as cf

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parent
TEM_ESPEAK = shutil.which("espeak-ng") is not None or shutil.which("espeak") is not None


def produto_valido(**over):
    data = {
        "name": "Produto Real de Teste",
        "product_kind": "physical",
        "source": "mercadolivre",
        "source_product_id": "MLB-TESTE-1",
        "url": "https://www.mercadolivre.com.br/p/MLB-TESTE-1",
        "affiliate_url": "https://example.com/afiliado?origem=teste",
        "price_brl": 249.9,
        "commission_percent": 10,
        "benefit": "Benefício real informado pelo operador",
        "rating": 4.5,
        "reviews_count": 1200,
        "demand_signal": 80,
        "available": True,
        "evidence": {"source_url": "https://www.mercadolivre.com.br/p/MLB-TESTE-1",
                     "reference": "observação do operador em 2026-12-09"},
    }
    data.update(over)
    return cf.register_product(data, collected_at=NOW)


class _Resp:
    def __init__(self, data):
        self._data = data
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
    def read(self, *a):
        return self._data


class FakeMcpClient:
    """Cliente MCP falso: registra chamadas e nunca gera mídia de verdade."""
    def __init__(self, safe, tmp):
        self.safe = safe
        self.tmp = Path(tmp)
        self.calls = []
    def list_tools(self):
        return ["check_provider_availability", "check_generation_cost", "generate_video",
                "generate_image", "check_generation_status", "download_video"]
    def call_tool(self, name, args=None, timeout=None):
        self.calls.append(name)
        args = args or {}
        if name == "check_provider_availability":
            return {"agnes": {"key_configured": True, "zero_cost_confirmed": self.safe},
                    "nvidia": {"key_configured": True, "zero_cost_confirmed": self.safe}}
        if name == "check_generation_cost":
            return {"provider": args.get("provider"), "media_type": args.get("media_type"),
                    "safe_to_generate": self.safe, "published_trial_price_usd": 0}
        if name == "generate_image":
            p = self.tmp / "gerada.png"; p.write_bytes(b"PNGFAKE")
            return {"status": "completed", "file": str(p)}
        if name == "generate_video":
            return {"status": "queued", "job_id": "job-1"}
        if name == "check_generation_status":
            return {"status": "completed"}
        if name == "download_video":
            p = self.tmp / (args.get("output_filename") or "baixado.mp4"); p.write_bytes(b"MP4FAKE")
            return {"status": "downloaded", "file": str(p)}
        raise AssertionError(name)


class TestCadastroValidacao(unittest.TestCase):
    def test_registro_manual_valido(self):
        p = produto_valido()
        self.assertEqual(p["price_cents_brl"], 24990)
        self.assertEqual(p["commission_percent"], 0.1)
        v = cf.validate_product(p, now=NOW)
        self.assertTrue(v["valid"], v)
        self.assertTrue(v["ready_for_campaign"])

    def test_registro_rejeita_valores_malformados(self):
        with self.assertRaises(ValueError):
            produto_valido(price_brl=-1)
        with self.assertRaises(ValueError):
            produto_valido(affiliate_url="http://example.com/x")

    def test_validacao_aponta_faltantes(self):
        p = cf.register_product({"name": "Só nome", "url": "https://example.com/p"},
                                collected_at=NOW)
        v = cf.validate_product(p, now=NOW)
        self.assertFalse(v["valid"])
        for f in ("affiliate_url", "price", "commission", "benefit", "evidence"):
            self.assertIn(f, v["errors"])

    def test_registro_por_url_usa_titulo_mas_nao_inventa_preco(self):
        html = b"""<html><head><title>Titulo Real XYZ</title>
        <meta property="og:description" content="Descricao da fonte ABC">
        </head><body></body></html>"""
        capturado = {}
        def fake_open(req, timeout=0):
            capturado["url"] = req.full_url
            return _Resp(html)
        p = cf.register_by_url("https://example.com/produto", opener=fake_open, collected_at=NOW)
        self.assertEqual(capturado["url"], "https://example.com/produto")
        self.assertEqual(p["name"], "Titulo Real XYZ")
        self.assertIsNone(p["price_cents_brl"])
        self.assertIn("Descricao da fonte ABC", p["evidence"]["observed_details"])


class TestAbordagensRoteiros(unittest.TestCase):
    def test_tres_abordagens_distintas(self):
        apps = cf.generate_approaches(produto_valido())
        self.assertEqual(len(apps), 3)
        self.assertEqual(len({a["id"] for a in apps}), 3)
        for a in apps:
            self.assertIn("Benefício real informado", a["narration_core"])
            self.assertIn("afiliado", a["narration_core"].lower())
        self.assertIn("Avaliação de 4.5/5", apps[0]["proof_line"])

    def test_prova_so_quando_dado_existe(self):
        p = cf.register_product({"name": "Minimo", "benefit": "Benefício informado"}, collected_at=NOW)
        apps = cf.generate_approaches(p)
        self.assertNotIn("Avaliação", apps[0]["proof_line"])
        self.assertIn("Consulte fotos", apps[0]["proof_line"])

    def test_roteiros_15_30_60(self):
        apps = cf.generate_approaches(produto_valido())
        scripts = cf.generate_scripts(produto_valido(), apps)
        self.assertEqual(len(scripts), 9)
        por_dur = {}
        for s in scripts:
            por_dur.setdefault(s["duration_seconds_target"], []).append(s)
        self.assertEqual(len(por_dur[15][0]["scenes"]), 3)
        self.assertEqual(len(por_dur[30][0]["scenes"]), 5)
        self.assertEqual(len(por_dur[60][0]["scenes"]), 6)
        w15, w30, w60 = (por_dur[d][0]["word_count"] for d in (15, 30, 60))
        self.assertTrue(w15 < w30 < w60)


class TestGatewayTrava(unittest.TestCase):
    def test_bloqueado_nao_chama_geracao(self):
        with tempfile.TemporaryDirectory() as td:
            fake = FakeMcpClient(safe=False, tmp=td)
            gw = cf.MediaGateway(client=fake)
            r_img = gw.generate_image("prompt", Path(td) / "x.png", provider="agnes")
            r_vid = gw.generate_video("prompt", Path(td) / "x.mp4", provider="nvidia", seconds=5)
            self.assertEqual(r_img["status"], "blocked")
            self.assertEqual(r_vid["status"], "blocked")
            self.assertNotIn("generate_image", fake.calls)
            self.assertNotIn("generate_video", fake.calls)

    def test_liberado_gera_e_copia(self):
        with tempfile.TemporaryDirectory() as td:
            fake = FakeMcpClient(safe=True, tmp=td)
            gw = cf.MediaGateway(client=fake, poll_attempts=2, poll_interval=0)
            r_img = gw.generate_image("prompt", Path(td) / "poster.png", provider="agnes")
            self.assertEqual(r_img["status"], "completed")
            self.assertTrue((Path(td) / "poster.png").exists())
            r_vid = gw.generate_video("prompt", Path(td) / "clip.mp4", provider="agnes", seconds=5)
            self.assertEqual(r_vid["status"], "completed")
            self.assertTrue((Path(td) / "clip.mp4").exists())
            self.assertIn("download_video", fake.calls)

    def test_cliente_stdio_com_servidor_fake(self):
        script = (
            "import sys, json\n"
            "tools=['check_provider_availability','check_generation_cost','generate_video',"
            "'generate_image','check_generation_status','download_video']\n"
            "for line in sys.stdin:\n"
            "    if not line.strip(): continue\n"
            "    m=json.loads(line)\n"
            "    if 'id' not in m: continue\n"
            "    meth=m.get('method'); params=m.get('params') or {}\n"
            "    if meth=='initialize': res={'protocolVersion':'2024-11-05','capabilities':{},"
            "'serverInfo':{'name':'fake','version':'1'}}\n"
            "    elif meth=='tools/list': res={'tools':[{'name':t} for t in tools]}\n"
            "    elif meth=='tools/call': res={'structuredContent':{'ok':True,'tool':params.get('name')}}\n"
            "    else: res={}\n"
            "    sys.stdout.write(json.dumps({'jsonrpc':'2.0','id':m['id'],'result':res})+'\\n'); sys.stdout.flush()\n"
        )
        with tempfile.TemporaryDirectory() as td:
            srv = Path(td) / "fake_server.py"
            srv.write_text(script, encoding="utf-8")
            client = cf.McpStdioClient([sys.executable, str(srv)], timeout=10)
            try:
                self.assertEqual(len(client.list_tools()), 6)
                r = client.call_tool("check_provider_availability", {})
                self.assertEqual(r, {"ok": True, "tool": "check_provider_availability"})
            finally:
                client.close()


class TestPaginaEditorFactory(unittest.TestCase):
    def test_pagina_rastreavel_responsiva(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "index.html"
            cf.render_page(produto_valido(), "camp-teste-1", out)
            html = out.read_text(encoding="utf-8")
            self.assertIn("alpha_campaign=camp-teste-1", html)
            self.assertIn("origem=teste", html)
            self.assertIn("viewport", html)
            self.assertIn("R$ 249.90", html)
            self.assertIn("Publicidade", html)

    @unittest.skipUnless(TEM_ESPEAK, "eSpeak/espeak-ng ausente neste ambiente")
    def test_editor_local(self):
        with tempfile.TemporaryDirectory() as td:
            scenes = [{"narration": "Olá. Confira o produto.", "visual": "Produto em destaque"},
                      {"narration": "Veja o benefício informado.", "visual": "Detalhe do benefício"}]
            r = cf.render_video(scenes, Path(td) / "video.mp4", target_seconds=6,
                                folder=Path(td) / "work")
            self.assertTrue(Path(r["video"]).exists())
            self.assertGreaterEqual(r["duration_seconds"], 5.5)
            self.assertLessEqual(r["duration_seconds"], 8.5)
            self.assertIn("Confira o produto", Path(r["srt"]).read_text(encoding="utf-8"))

    def test_factory_sem_render(self):
        with tempfile.TemporaryDirectory() as td:
            fake = FakeMcpClient(safe=False, tmp=td)
            gw = cf.MediaGateway(client=fake)
            m = cf.create_campaign(produto_valido(), Path(td) / "out", media_gateway=gw, render=False)
            root = Path(m["campaign_dir"])
            self.assertFalse(m["readiness"]["ready"])
            self.assertTrue(any(b.startswith("vídeos não renderizados") for b in m["readiness"]["blockers"]))
            self.assertTrue((root / "page" / "index.html").exists())
            self.assertEqual(len(list((root / "scripts").glob("*.md"))), 9)
            for ch in ("youtube-shorts", "instagram-reels", "tiktok", "facebook"):
                self.assertTrue((root / "exports" / ch / "copy.txt").exists(), ch)
            self.assertIn("alpha_campaign=" + m["campaign_id"], m["tracking"]["affiliate_url_tracked"])

    @unittest.skipUnless(TEM_ESPEAK, "eSpeak/espeak-ng ausente neste ambiente")
    def test_factory_render_bloqueado_usa_editor_local(self):
        with tempfile.TemporaryDirectory() as td:
            fake = FakeMcpClient(safe=False, tmp=td)
            gw = cf.MediaGateway(client=fake)
            m = cf.create_campaign(produto_valido(), Path(td) / "out", media_gateway=gw,
                                   render=True, durations=(15,))
            self.assertTrue(m["readiness"]["ready"], m["readiness"])
            self.assertGreater(m["videos_rendered"]["15"], 10)
            self.assertLess(m["videos_rendered"]["15"], 25)
            root = Path(m["campaign_dir"])
            self.assertTrue((root / "exports" / "youtube-shorts" / f"video-{m['campaign_id']}.mp4").exists())
            statuses = [x["status"] for x in m["media"]]
            self.assertIn("blocked", statuses)
            self.assertNotIn("generate_video", fake.calls)

    def test_cli_fluxo(self):
        with tempfile.TemporaryDirectory() as td:
            out_prod = str(Path(td) / "produto.json")

            def run(*args):
                return subprocess.run([sys.executable, "content_factory.py", *args],
                                      cwd=ROOT, capture_output=True, text=True,
                                      encoding="utf-8", timeout=180)
            r = run("import-manual", "examples/manual_product_demo.json", "--out", out_prod)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue(json.loads(r.stdout)["validation"]["valid"])
            r = run("create", out_prod, "--out", str(Path(td) / "camp"), "--no-render", "--no-ai")
            self.assertEqual(r.returncode, 0, r.stderr)
            # Produto inválido: erro limpo, sem traceback
            bad = Path(td) / "bad.json"
            bad.write_text(json.dumps({"name": "Sem dados"}), encoding="utf-8")
            r = run("create", str(bad), "--out", str(Path(td) / "camp2"), "--no-render", "--no-ai")
            self.assertEqual(r.returncode, 2)
            self.assertIn("Erro:", r.stderr)
            self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
