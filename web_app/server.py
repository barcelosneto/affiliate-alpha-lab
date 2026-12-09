"""Servidor web local do Affiliate Alpha Lab (V0.6).

Stdlib apenas (http.server). Liga 127.0.0.1 e abre o navegador; os dados
ficam no SQLite do projeto. Cada requisição usa uma sessão nova do
RadarService (conexão SQLite por requisição, sem estado compartilhado).
"""

import argparse
import json
import mimetypes
import sys
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent
STATIC_DIR = WEB_DIR / "static"
PROJECT_ROOT = WEB_DIR.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import commercial_intelligence as ci  # noqa: E402
from desktop_app.radar_service import RadarService  # noqa: E402


def _default_factory():
    return RadarService(root=PROJECT_ROOT)


def make_handler(service_factory):
    class Handler(BaseHTTPRequestHandler):
        server_version = "AffiliateAlphaLab/0.6"
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):  # silencioso
            pass

        def _send(self, body, status=200, content_type="application/json"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            elif isinstance(body, str):
                body = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _error(self, exc):
            if isinstance(exc, ci.SourceUnavailable):
                self._send({"error": str(exc)}, 502)
            elif isinstance(exc, FileNotFoundError):
                self._send({"error": str(exc)}, 404)
            elif isinstance(exc, ValueError):
                self._send({"error": str(exc)}, 400)
            else:
                self._send({"error": f"{type(exc).__name__}: {exc}"}, 500)

        def _read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0:
                return {}
            if length > 5 * 1024 * 1024:
                raise ValueError("payload grande demais (máx. 5 MB)")
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def _with_service(self, fn):
            svc = service_factory()
            try:
                return fn(svc)
            finally:
                svc.close()

        def _serve_static(self, rel):
            target = (STATIC_DIR / rel).resolve()
            if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
                self._send({"error": "arquivo não encontrado"}, 404)
                return
            mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self._send(target.read_bytes(), 200, mime)

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)
            try:
                if path == "/":
                    self._serve_static("index.html")
                elif path.startswith("/static/"):
                    self._serve_static(path.removeprefix("/static/"))
                elif path == "/api/health":
                    self._send({"ok": True, "app": "Affiliate Alpha Lab", "version": "0.6.0"})
                elif path == "/api/dashboard":
                    self._send(self._with_service(lambda s: s.dashboard()))
                elif path == "/api/sources":
                    self._send(self._with_service(lambda s: s.sources_status()))
                elif path == "/api/products":
                    def conv(name):
                        vals = qs.get(name)
                        return int(vals[0]) if vals else None
                    filters = {
                        "source": (qs.get("source") or [None])[0] or None,
                        "product_kind": (qs.get("kind") or [None])[0] or None,
                        "data_kind": (qs.get("data_kind") or [None])[0] or None,
                        "query": (qs.get("q") or [""])[0],
                        "min_price_cents": conv("min_price"),
                        "max_price_cents": conv("max_price"),
                        "min_demand": conv("min_demand"),
                        "min_commission_cents": conv("min_commission"),
                    }
                    self._send(self._with_service(lambda s: s.list_products(filters)))
                elif path.startswith("/api/products/") and path.endswith("/history"):
                    parts = path.split("/")
                    source, pid = parts[3], urllib.parse.unquote(parts[4])
                    def hist(s):
                        return {"history": s.history(source, pid),
                                "evolution": s.evolution(source, pid)}
                    self._send(self._with_service(hist))
                elif path == "/api/intelligence/ranking":
                    include_demo = (qs.get("include_demo") or ["0"])[0] in ("1", "true", "True")
                    self._send(self._with_service(
                        lambda s: s.intelligence_ranking(include_demo=include_demo)))
                elif path == "/api/intelligence/top5":
                    self._send(self._with_service(lambda s: s.intelligence_top5()))
                elif path == "/api/intelligence/premissas":
                    self._send(self._with_service(lambda s: s.load_premises_raw()))
                elif path == "/api/config/amazon-tag":
                    self._send(self._with_service(lambda s: {"tag": s.get_amazon_tag()}))
                else:
                    self._send({"error": "rota não encontrada"}, 404)
            except Exception as exc:
                self._error(exc)

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                data = self._read_json()
                if path == "/api/products/fetch-ml":
                    self._send(self._with_service(
                        lambda s: s.fetch_ml_item(data.get("item_id", ""))))
                elif path == "/api/products/search":
                    self._send(self._with_service(lambda s: s.search_marketplace(
                        data.get("source") or "mercadolivre", data.get("query", ""),
                        limit=int(data.get("limit") or 20))))
                elif path == "/api/products/save-search":
                    obs = data.get("observations") or []
                    self._send({"saved": self._with_service(
                        lambda s: s.save_search_results(obs))})
                elif path == "/api/products/commission":
                    self._send(self._with_service(lambda s: s.set_commission(
                        data.get("source"), data.get("product_id"),
                        commission_brl=data.get("commission_brl"),
                        commission_percent=data.get("commission_percent"),
                        evidence=data.get("evidence"))), 201)
                elif path == "/api/products/manual":
                    self._send(self._with_service(
                        lambda s: s.register_manual(data.get("form") or {})), 201)
                elif path == "/api/import-json":
                    self._send(self._with_service(lambda s: s.import_payload_object(
                        data.get("payload"), source=data.get("source"),
                        data_kind=data.get("data_kind"))))
                elif path == "/api/import-csv":
                    n = self._with_service(lambda s: s.import_csv_text(data.get("content", "")))
                    self._send({"imported": n})
                elif path == "/api/intelligence/premissas":
                    saved = self._with_service(lambda s: s.save_premises(data.get("default") or {}))
                    self._send({"saved": True, "normalized": saved})
                elif path == "/api/config/amazon-tag":
                    tag = self._with_service(lambda s: s.set_amazon_tag(data.get("tag", "")))
                    self._send({"tag": tag})
                elif path == "/api/products/amazon-link":
                    link = self._with_service(lambda s: s.amazon_affiliate_link(
                        data.get("source"), data.get("product_id")))
                    self._send({"affiliate_url": link})
                elif path == "/api/intelligence/brief":
                    text = self._with_service(lambda s: s.brief_for(
                        data.get("source"), data.get("product_id")))
                    self._send({"markdown": text})
                elif path == "/api/intelligence/send-selection":
                    keys = [tuple(k) for k in (data.get("keys") or [])]
                    self._send(self._with_service(lambda s: s.send_to_intelligence(keys)))
                elif path == "/api/shutdown":
                    self._send({"bye": True})
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
                else:
                    self._send({"error": "rota não encontrada"}, 404)
            except Exception as exc:
                self._error(exc)

    return Handler


def create_server(host="127.0.0.1", port=8765, service_factory=None):
    factory = service_factory or _default_factory
    server = ThreadingHTTPServer((host, int(port)), make_handler(factory))
    server.daemon_threads = True
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description="Affiliate Alpha Lab — web local")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    server = create_server(args.host, args.port)
    url = f"http://{args.host}:{server.server_address[1]}/"
    print(f"Affiliate Alpha Lab em {url} (Ctrl+C para encerrar; ou botão Encerrar na interface)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
