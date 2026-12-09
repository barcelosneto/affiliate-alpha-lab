"""Homologação de geração de vídeo por IA (Agnes / NVIDIA) — V0.4.

Mecanismo automatizado de verificação de elegibilidade gratuita que
NÃO remove nem contorna a trava financeira do MCP Affiliate Media
Studio: ele apenas observa (status MCP, preço publicado e sondas
oficiais somente-leitura) e explica, por provedor, exatamente o que
falta. O marcador de custo-zero continua sendo uma atestação humana
no painel do provedor (configure_credentials.py do plugin).

Nenhum comando deste módulo chama ferramentas de geração, exceto
`attempt`, que delega ao MediaGateway — e este só gera com
`safe_to_generate` confirmado pelo servidor.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import commercial_intelligence as ci
import content_factory as cf

EXPERIMENTAL_PROMPT = (
    "Photorealistic commercial video: a black espresso machine serving coffee "
    "in a modern kitchen, realistic steam rising, cinematic lighting, "
    "slow camera push-in, vertical composition")

PROVIDERS = {
    "agnes": {
        "label": "Agnes Video 2.5 Flash",
        "model": "agnes-video-2.5-flash",
        "docs": [
            "https://wiki.agnes-ai.com/en/docs/agnes-video-25-flash.md",
            "https://wiki.agnes-ai.com/en/docs/pricing.md",
            "https://wiki.agnes-ai.com/en/docs/overview.md",
            "https://wiki.agnes-ai.com/en/docs/tokenplan.md",
        ],
        "api_verifiable_eligibility": False,
        "eligibility_basis": "Console da conta: a fatura é a fonte da verdade; o "
                             "preço de trial ($0/s) vale apenas para usuários default. "
                             "Nenhum endpoint de billing/elegibilidade consta no índice "
                             "oficial da documentação.",
    },
    "nvidia": {
        "label": "NVIDIA Cosmos 3 Nano",
        "model": "cosmos3-nano (endpoint hospedado de trial)",
        "docs": [
            "https://build.nvidia.com/nvidia/cosmos3-nano",
            "https://build.nvidia.com/nvidia/cosmos3-nano/apireference",
            "https://openmdw.ai/license/1-1/",
        ],
        "api_verifiable_eligibility": False,
        "eligibility_basis": "A API reference oficial lista apenas o POST de geração; "
                             "não há endpoint documentado de conta/cota/chaves para "
                             "provar elegibilidade sem gerar. Trial tem termos próprios "
                             "e SynthID obrigatório.",
    },
}

HUMAN_STEPS = {
    "agnes": [
        "Entrar no console da Agnes e abrir o gerenciamento de API Keys: confirmar "
        "que a chave em uso é do tipo Free/Default (chave Agent Plan/Token Plan é "
        "cobrada pelo preço de lista, sem o trial).",
        "Confirmar no console/fatura que agnes-video-2.5-flash está a US$ 0/s para "
        "esta conta (Angel User Trial Price) e que não há fallback pago.",
        "Rodar o configure_credentials.py do plugin "
        "(~/.codex/plugins/affiliate-media-studio/) e digitar CONFIRM ZERO COST "
        "somente se o passo anterior estiver visualmente confirmado.",
        "Reexecutar: python media_homologation.py diagnose",
    ],
    "nvidia": [
        "Entrar no build.nvidia.com: confirmar créditos/cota do trial, chave ativa "
        "e o endpoint cosmos3-nano habilitado para a conta (a sonda de rede daqui "
        "recebeu HTTP 404 na rota documentada).",
        "Ler os NVIDIA API Trial Terms e o OpenMDW-1.1 (este último não restringe "
        "outputs; os termos do trial hospedado sim governam o uso do endpoint).",
        "Rodar o configure_credentials.py do plugin e digitar CONFIRM ZERO COST "
        "somente com o trial confirmado no painel.",
        "Reexecutar: python media_homologation.py diagnose",
    ],
}


def _redact(text, secret):
    if secret:
        return str(text).replace(secret, "<redacted>")
    return str(text)


def _default_runner(args):
    r = subprocess.run(args, capture_output=True, text=True, timeout=40)
    return r.returncode, r.stdout or "", r.stderr or ""


def probe_agnes_models(env=None, runner=None, timeout=20):
    """GET oficial /v1/models (somente metadados). Nunca devolve a chave."""
    env = os.environ if env is None else env
    key = (env.get("AGNES_API_KEY") or "").strip()
    if not key:
        return {"ok": False, "http_status": None, "transport": None,
                "error": "key_missing_env", "models_video_image": [], "has_target_model": False}
    runner = runner or _default_runner
    if shutil.which("curl"):
        args = ["curl", "-sS", "--ssl-revoke-best-effort", "--max-time", str(timeout),
                "-H", f"Authorization: Bearer {key}", "-H", "Accept: application/json",
                "-w", "\n%{http_code}", "https://apihub.agnes-ai.com/v1/models"]
        transport = "curl_schannel"
    else:
        return {"ok": False, "http_status": None, "transport": "urllib_no_curl",
                "error": "curl ausente; sonda não executada para não mascarar TLS",
                "models_video_image": [], "has_target_model": False}
    try:
        _rc, out, _err = runner(args)
    except Exception as exc:
        return {"ok": False, "http_status": None, "transport": transport,
                "error": _redact(f"{type(exc).__name__}: {exc}", key)[:200],
                "models_video_image": [], "has_target_model": False}
    body, _, code_txt = out.rpartition("\n")
    try:
        http_status = int(code_txt.strip())
    except ValueError:
        http_status = None
    models = []
    try:
        data = json.loads(body)
        models = [m.get("id") for m in data.get("data", [])
                  if "video" in str(m.get("id", "")) or "image" in str(m.get("id", ""))]
    except Exception:
        models = []
    return {"ok": http_status == 200, "http_status": http_status, "transport": transport,
            "error": None if http_status == 200 else f"http_{http_status}",
            "models_video_image": models,
            "has_target_model": "agnes-video-2.5-flash" in models}


def probe_nvidia_reachability(runner=None, timeout=20):
    """GET na rota documentada (esperado 404): só prova alcance, não auth/cota."""
    runner = runner or _default_runner
    if not shutil.which("curl"):
        return {"ok": False, "http_status": None, "transport": None,
                "error": "curl ausente", "note": "sem sonda de rede disponível"}
    args = ["curl", "-sS", "-I", "--ssl-revoke-best-effort", "--max-time", str(timeout),
            "https://ai.api.nvidia.com/v1/cosmos/nvidia/cosmos3-nano"]
    try:
        _rc, out, _err = runner(args)
    except Exception as exc:
        return {"ok": False, "http_status": None, "transport": "curl_schannel",
                "error": f"{type(exc).__name__}: {exc}"[:200]}
    first = out.splitlines()[0] if out.splitlines() else ""
    parts = first.split()
    status = None
    if len(parts) >= 2 and parts[1].isdigit():
        status = int(parts[1])
    return {"ok": status is not None, "http_status": status, "transport": "curl_schannel",
            "error": None,
            "note": "GET em endpoint POST: 404 não valida chave nem cota; "
                    "a API reference não documenta endpoint de conta/cota."}


def probe_agnes_via_mcp(gateway):
    """Sonda autenticada executada pelo processo MCP (httpx + truststore).

    Retorna None quando o gateway não expõe a ferramenta (versões antigas),
    permitindo o fallback para a sonda curl somente-leitura.
    """
    if gateway is None or not hasattr(gateway, "list_agnes_models"):
        return None
    try:
        r = gateway.list_agnes_models()
    except Exception as exc:
        return {"ok": False, "http_status": None, "transport": "mcp_server_httpx_truststore",
                "error": type(exc).__name__, "models_video_image": [], "has_target_model": False}
    if not isinstance(r, dict):
        return {"ok": False, "http_status": None, "transport": "mcp_server_httpx_truststore",
                "error": "invalid_response", "models_video_image": [], "has_target_model": False}
    return {"ok": r.get("status") == "ok", "http_status": r.get("http_status"),
            "transport": "mcp_server_httpx_truststore",
            "error": None if r.get("status") == "ok" else str(r.get("reason") or r.get("detail") or r.get("status")),
            "models_video_image": r.get("models_video_image") or [],
            "has_target_model": bool(r.get("has_target_model"))}


def diagnose_provider(provider, availability_entry, cost_entry, probe):
    avail = availability_entry or {}
    cost = cost_entry or {}
    key_present = bool(avail.get("key_configured"))
    marker = bool(avail.get("zero_cost_confirmed"))
    published_zero = cost.get("published_trial_price_usd") == 0
    server_safe = bool(cost.get("safe_to_generate")) and marker
    reasons = []
    if not key_present:
        reasons.append("KEY_MISSING")
    if not marker:
        reasons.append("HUMAN_ZERO_COST_CONFIRMATION_MISSING")
        reasons.append("TEMPORAL_VALIDITY_NOT_ESTABLISHED")
    if not published_zero:
        reasons.append("PUBLISHED_TRIAL_PRICE_NOT_ZERO")
    if provider == "agnes":
        if probe is not None and not probe.get("ok"):
            reasons.append("AUTH_OR_MODELS_PROBE_FAILED")
        reasons.append("ACCOUNT_ELIGIBILITY_CONSOLE_ONLY")
    else:
        reasons.append("AUTH_AND_QUOTA_NOT_API_VERIFIABLE")
        reasons.append("ACCOUNT_ELIGIBILITY_CONSOLE_ONLY")
    if server_safe and (provider == "nvidia" or (probe or {}).get("ok")):
        verdict = "eligible_by_human_marker_and_probes"
    elif marker:
        verdict = "blocked_other_reason"
    else:
        verdict = "blocked_human_confirmation_required"
    return {
        "provider": provider,
        "label": PROVIDERS[provider]["label"],
        "model": PROVIDERS[provider]["model"],
        "docs": PROVIDERS[provider]["docs"],
        "checks": {
            "key_present": key_present,
            "human_zero_cost_marker": marker,
            "marker_temporal_valid": marker,
            "zero_cost_expires_at": cost.get("zero_cost_expires_at") or avail.get("zero_cost_expires_at"),
            "published_trial_price_usd": cost.get("published_trial_price_usd"),
            "list_price_usd_for_request": cost.get("list_price_usd"),
            "server_safe_to_generate": server_safe,
            "auth_probe_ok": (probe or {}).get("ok") if probe else None,
        },
        "probe": probe,
        "api_verifiable_eligibility": False,
        "eligibility_basis": PROVIDERS[provider]["eligibility_basis"],
        "reasons": reasons,
        "verdict": verdict,
        "safe_to_generate_mirror": verdict == "eligible_by_human_marker_and_probes",
        "next_human_steps": HUMAN_STEPS[provider],
    }


def _pop_provider_env():
    """Remove chaves do ambiente do subprocesso MCP (usa só o Credential Manager)."""
    removed = {}
    for k in ("AGNES_API_KEY", "NVIDIA_API_KEY"):
        if k in os.environ:
            removed[k] = os.environ.pop(k)
    return removed


def verify_eligibility(gateway=None, *, probe=True, env=None, runner=None):
    owns = gateway is None
    gw = gateway or cf.MediaGateway(command=cf.default_mcp_command())
    removed = _pop_provider_env() if owns else {}
    try:
        st = gw.status()
        providers = {}
        for provider in ("agnes", "nvidia"):
            avail = (st.get("availability") or {}).get(provider) or {}
            cost = (st.get("costs") or {}).get(f"{provider}:video") or {}
            if not probe:
                probe_res = None
            elif provider == "agnes":
                probe_res = probe_agnes_via_mcp(gw)
                if probe_res is None:
                    probe_res = probe_agnes_models(env=env, runner=runner)
            else:
                probe_res = probe_nvidia_reachability(runner=runner)
            providers[provider] = diagnose_provider(provider, avail, cost, probe_res)
        return {
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "mcp_available": bool(st.get("available")),
            "mcp_tools": st.get("tools") or [],
            "generation_attempted": False,
            "experimental_prompt": EXPERIMENTAL_PROMPT,
            "providers": providers,
        }
    finally:
        if owns:
            gw.close()
            os.environ.update(removed)


def validate_mp4(path):
    p = Path(path)
    result = {"exists": p.exists(), "bytes": p.stat().st_size if p.exists() else 0}
    if not p.exists():
        return result
    with open(p, "rb") as f:
        result["ftyp_header_ok"] = f.read(8)[4:8] == b"ftyp"
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            out = subprocess.run(
                [ffprobe, "-v", "error", "-show_entries",
                 "stream=codec_name,width,height:format=duration",
                 "-of", "json", str(p)], capture_output=True, text=True, timeout=30)
            data = json.loads(out.stdout or "{}")
            streams = data.get("streams") or []
            video = next((s for s in streams if s.get("codec_name") not in (None,)), None)
            result["ffprobe_ok"] = bool(video)
            result["video_stream"] = video
            result["duration_seconds"] = float((data.get("format") or {}).get("duration") or 0) or None
        except Exception as exc:
            result["ffprobe_ok"] = False
            result["ffprobe_error"] = type(exc).__name__
    return result


def attempt_experimental_video(out_path, *, provider="agnes", gateway=None):
    """Produz o vídeo experimental de 5 s SOMENTE se a trava liberar."""
    owns = gateway is None
    gw = gateway or cf.MediaGateway(command=cf.default_mcp_command(), poll_attempts=90, poll_interval=3)
    removed = _pop_provider_env() if owns else {}
    started = time.monotonic()
    try:
        if provider == "agnes":
            res = gw.generate_video(EXPERIMENTAL_PROMPT, out_path, provider="agnes", seconds=5,
                                    aspect_ratio="9:16")
            res["provider_note"] = "Agnes: size=720P fixo no servidor; aspect_ratio=9:16 (720x1280)"
        elif provider == "nvidia":
            res = gw.generate_video(EXPERIMENTAL_PROMPT, out_path, provider="nvidia",
                                    seconds=5, resolution="720_9_16", num_frames=121)
        else:
            raise ValueError(f"provider inválido: {provider!r}")
        res = dict(res)
        res["prompt"] = EXPERIMENTAL_PROMPT
        res["seconds_requested"] = 5
        res["processing_seconds"] = round(time.monotonic() - started, 2)
        if res.get("status") == "completed":
            res["validation"] = validate_mp4(out_path)
            res["cost_effective_usd"] = 0.0  # somente alcançável com safe_to_generate=true
        else:
            res["validation"] = validate_mp4(out_path)
            res["cost_effective_usd"] = None  # nada gerado/cobrado por este caminho
        return res
    finally:
        if owns:
            gw.close()
            os.environ.update(removed)


def main(argv=None):
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8")
        except Exception:
            pass
    a = argparse.ArgumentParser(description="Homologação de vídeo por IA (Agnes/NVIDIA) — sem bypass")
    sub = a.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("diagnose"); b.add_argument("--no-probe", action="store_true")
    b = sub.add_parser("attempt"); b.add_argument("--provider", default="agnes", choices=["agnes", "nvidia"])
    b.add_argument("--out", required=True)
    args = a.parse_args(argv)
    try:
        if args.cmd == "diagnose":
            print(json.dumps(verify_eligibility(probe=not args.no_probe), ensure_ascii=False, indent=2))
            return 0
        if args.cmd == "attempt":
            r = attempt_experimental_video(args.out, provider=args.provider)
            print(json.dumps(r, ensure_ascii=False, indent=2))
            return 0 if r.get("status") == "completed" else 2
    except (ValueError, ci.SourceUnavailable, RuntimeError, OSError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
