"""Testes da homologação de vídeo por IA (trava financeira preservada)."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import content_factory as cf
import media_homologation as mh


def avail(p="agnes", key=True, marker=False):
    return {p: {"key_configured": key, "zero_cost_confirmed": marker}}


def cost(safe=False, trial=0, lst=0.125):
    return {"safe_to_generate": safe, "published_trial_price_usd": trial, "list_price_usd": lst}


class FakeGatewayStatus:
    def __init__(self, marker=False):
        self.marker = marker
        self.calls = []
    def status(self):
        self.calls.append("status")
        return {"available": True, "tools": ["check_provider_availability"],
                "availability": {"agnes": {"key_configured": True, "zero_cost_confirmed": self.marker},
                                 "nvidia": {"key_configured": True, "zero_cost_confirmed": self.marker}},
                "costs": {"agnes:video": cost(safe=self.marker), "nvidia:video": cost(safe=self.marker, lst=0)}}
    def close(self):
        pass


class FakeMcp:
    def __init__(self, safe, tmp):
        self.safe = safe; self.tmp = Path(tmp); self.calls = []
    def list_tools(self):
        return ["generate_video"]
    def call_tool(self, name, args=None, timeout=None):
        self.calls.append(name)
        args = args or {}
        if name == "check_provider_availability":
            return {"agnes": {"key_configured": True, "zero_cost_confirmed": self.safe},
                    "nvidia": {"key_configured": True, "zero_cost_confirmed": self.safe}}
        if name == "check_generation_cost":
            return {"safe_to_generate": self.safe, "published_trial_price_usd": 0, "list_price_usd": 0.125}
        if name == "generate_video":
            return {"status": "queued", "job_id": "job-1"}
        if name == "check_generation_status":
            return {"status": "completed"}
        if name == "download_video":
            p = self.tmp / (args.get("output_filename") or "v.mp4")
            p.write_bytes(b"\x00\x00\x00\x18ftypmp42FAKE")
            return {"status": "downloaded", "file": str(p)}
        if name == "generate_image":
            p = self.tmp / "i.png"; p.write_bytes(b"PNG")
            return {"status": "completed", "file": str(p)}
        raise AssertionError(name)


class TestDiagnose(unittest.TestCase):
    def test_bloqueio_por_confirmacao_humana(self):
        d = mh.diagnose_provider("agnes", avail()["agnes"], cost(),
                                 {"ok": True, "http_status": 200})
        self.assertEqual(d["verdict"], "blocked_human_confirmation_required")
        self.assertIn("HUMAN_ZERO_COST_CONFIRMATION_MISSING", d["reasons"])
        self.assertFalse(d["safe_to_generate_mirror"])
        self.assertFalse(d["api_verifiable_eligibility"])

    def test_elegivel_quando_marcador_e_sonda_ok(self):
        d = mh.diagnose_provider("agnes", avail(marker=True)["agnes"], cost(safe=True),
                                 {"ok": True, "http_status": 200})
        self.assertEqual(d["verdict"], "eligible_by_human_marker_and_probes")
        self.assertTrue(d["safe_to_generate_mirror"])

    def test_sem_chave_e_nvidia_sem_sonda_de_auth(self):
        d = mh.diagnose_provider("nvidia", avail("nvidia", key=False)["nvidia"],
                                 cost(lst=0), {"ok": True, "http_status": 404})
        self.assertIn("KEY_MISSING", d["reasons"])
        self.assertIn("AUTH_AND_QUOTA_NOT_API_VERIFIABLE", d["reasons"])
        self.assertEqual(d["verdict"], "blocked_human_confirmation_required")


class TestSondaAgnes(unittest.TestCase):
    def test_probe_models_ok_e_sem_vazar_chave(self):
        segredo = "CHAVE-FAKE-NAO-EXIBIR"
        captured = {}
        def fake_runner(args):
            captured["args"] = args
            body = json.dumps({"data": [{"id": "agnes-video-2.5-flash"}, {"id": "x"}]})
            return 0, body + "\n200", ""
        r = mh.probe_agnes_models(env={"AGNES_API_KEY": segredo}, runner=fake_runner)
        self.assertTrue(r["ok"])
        self.assertTrue(r["has_target_model"])
        self.assertIn(segredo, captured["args"][captured["args"].index("-H") + 1])  # usada no header
        self.assertNotIn(segredo, json.dumps(r))  # nunca no resultado

    def test_probe_sem_chave_nao_chama_runner(self):
        def boom(args):
            raise AssertionError("runner não deveria ser chamado")
        r = mh.probe_agnes_models(env={}, runner=boom)
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"], "key_missing_env")


class TestVerifyAttempt(unittest.TestCase):
    def test_verify_nao_tenta_geracao(self):
        fake = FakeGatewayStatus(marker=False)
        seen = []
        def fake_probe_agnes(**kw):
            seen.append("agnes"); return {"ok": True}
        orig = mh.probe_agnes_models
        mh.probe_agnes_models = fake_probe_agnes
        try:
            out = mh.verify_eligibility(gateway=fake, probe=True)
        finally:
            mh.probe_agnes_models = orig
        self.assertFalse(out["generation_attempted"])
        self.assertEqual(out["providers"]["agnes"]["verdict"], "blocked_human_confirmation_required")

    def test_attempt_bloqueado_nao_gera(self):
        with tempfile.TemporaryDirectory() as td:
            fake = FakeMcp(safe=False, tmp=td)
            gw = cf.MediaGateway(client=fake)
            out = Path(td) / "esp.mp4"
            r = mh.attempt_experimental_video(out, provider="agnes", gateway=gw)
            self.assertEqual(r["status"], "blocked")
            self.assertFalse(out.exists())
            self.assertNotIn("generate_video", fake.calls)
            self.assertIsNone(r["cost_effective_usd"])

    def test_attempt_sinaliza_erro_http_sem_voice_id(self):
        class FakeErr(FakeMcp):
            def call_tool(self, name, args=None, timeout=None):
                if name == "generate_video":
                    self.calls.append(name)
                    return {"text": "Client error '402 Payment Required' for url 'https://apihub.agnes-ai.com/v1/videos'"}
                return super().call_tool(name, args, timeout)
        with tempfile.TemporaryDirectory() as td:
            fake = FakeErr(safe=True, tmp=td)
            gw = cf.MediaGateway(client=fake, poll_attempts=1, poll_interval=0)
            r = mh.attempt_experimental_video(Path(td) / "x.mp4", provider="agnes", gateway=gw)
            self.assertEqual(r["status"], "error")
            self.assertIn("402", r["detail"])
            self.assertEqual(fake.calls.count("generate_video"), 1)

    def test_attempt_liberado_copia_e_valida(self):
        with tempfile.TemporaryDirectory() as td:
            fake = FakeMcp(safe=True, tmp=td)
            gw = cf.MediaGateway(client=fake, poll_attempts=2, poll_interval=0)
            out = Path(td) / "esp.mp4"
            r = mh.attempt_experimental_video(out, provider="agnes", gateway=gw)
            self.assertEqual(r["status"], "completed")
            self.assertTrue(out.exists())
            self.assertTrue(r["validation"]["ftyp_header_ok"])
            self.assertEqual(r["cost_effective_usd"], 0.0)


class TestTemporalFallbackAuditoria(unittest.TestCase):
    def test_diagnose_expoe_validade_temporal(self):
        avail_entry = {"key_configured": True, "zero_cost_confirmed": True,
                       "zero_cost_expires_at": "2999-01-01T00:00:00+00:00"}
        cost_entry = {"safe_to_generate": True, "published_trial_price_usd": 0,
                      "zero_cost_expires_at": "2999-01-01T00:00:00+00:00", "paid_fallback_blocked": True}
        d = mh.diagnose_provider("agnes", avail_entry, cost_entry, {"ok": True})
        self.assertTrue(d["checks"]["marker_temporal_valid"])
        self.assertEqual(d["checks"]["zero_cost_expires_at"], "2999-01-01T00:00:00+00:00")
        self.assertTrue(d["safe_to_generate_mirror"])

    def test_verify_prefere_sonda_via_mcp(self):
        class GW(FakeGatewayStatus):
            def list_agnes_models(self):
                return {"status": "ok", "http_status": 200,
                        "models_video_image": ["agnes-video-2.5-flash"], "has_target_model": True}
        def explode(**kw):
            raise AssertionError("curl não deveria ser usado havendo sonda MCP")
        orig = mh.probe_agnes_models
        mh.probe_agnes_models = explode
        try:
            out = mh.verify_eligibility(gateway=GW(marker=False), probe=True)
        finally:
            mh.probe_agnes_models = orig
        probe = out["providers"]["agnes"]["probe"]
        self.assertEqual(probe["transport"], "mcp_server_httpx_truststore")
        self.assertTrue(probe["ok"])

    def test_logica_do_servidor_temporal_fallback_auditoria(self):
        plugin_py = Path.home() / ".codex/plugins/affiliate-media-studio/.venv/Scripts/python.exe"
        server_py = Path.home() / ".codex/plugins/affiliate-media-studio/server.py"
        if not plugin_py.exists() or not server_py.exists():
            self.skipTest("venv/servidor MCP do plugin ausente neste ambiente")
        script = (
            "import json,os,sys,tempfile\n"
            "from pathlib import Path\n"
            "tmp=tempfile.mkdtemp(prefix='mcp-audit-test-')\n"
            "os.environ['AFFILIATE_MEDIA_OUTPUT_DIR']=tmp\n"
            f"sys.path.insert(0, r'{server_py.parent}')\n"
            "import server\n"
            "server._credential=lambda name: None  # isola cenários sintéticos do marcador real\n"
            "def sm(v):\n"
            "    os.environ['AFFILIATE_MEDIA_AGNES_ZERO_COST_CONFIRMED']=v\n"
            "sm('yes'); print('plain:', server._zero_cost_confirmed('agnes'))\n"
            "sm('yes|2000-01-01T00:00:00Z'); print('expired:', server._zero_cost_confirmed('agnes'))\n"
            "sm('yes|2999-01-01T00:00:00Z'); print('future:', server._zero_cost_confirmed('agnes'))\n"
            "c=server._safe_cost('agnes','video',5); print('safe:', c['safe_to_generate'], c.get('paid_fallback_blocked'))\n"
            "print('fallback:', server._free_only_ok({'published_trial_price_usd': 0.025}, True))\n"
            "server._audit_generation(provider='agnes', media_type='video', status='blocked', seconds=5, prompt='prompt-x', cost=c, reason='t')\n"
            "lines=(Path(tmp)/'audit_generation.jsonl').read_text(encoding='utf-8').strip().splitlines()\n"
            "rec=json.loads(lines[0]); print('audit:', len(lines), rec['status'], 'prompt-x' in json.dumps(rec))\n"
        )
        r = subprocess.run([str(plugin_py), "-c", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("plain: False", r.stdout)
        self.assertIn("expired: False", r.stdout)
        self.assertIn("future: True", r.stdout)
        self.assertIn("fallback: False", r.stdout)
        self.assertIn("audit: 1 blocked False", r.stdout)


if __name__ == "__main__":
    unittest.main()
