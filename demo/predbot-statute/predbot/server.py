"""Zero-extra-dependency HTTP server for PredBot (static UI + /health + /assess)."""
from __future__ import annotations

import argparse
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import sys
from urllib.parse import unquote, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from predbot.statutes import ARTICLES  # noqa: E402

MAX_FACTS_CHARS = 12000
MAX_BODY_BYTES = 128 * 1024
_CANDIDATE_STATIC_DIR = os.path.join(HERE, "static")
DEFAULT_STATIC_DIR = _CANDIDATE_STATIC_DIR if os.path.isdir(_CANDIDATE_STATIC_DIR) else os.path.dirname(HERE)

_MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def create_server(
    host: str,
    port: int,
    assess_fn: Callable[[str], dict],
    static_dir: str | None = None,
    quiet: bool = True,
) -> ThreadingHTTPServer:
    resolved_static = os.path.realpath(static_dir or DEFAULT_STATIC_DIR)
    supported_articles = sorted(ARTICLES.keys())

    class PredBotHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args) -> None:
            if not quiet:
                super().log_message(fmt, *args)

        def _send_json(self, status: int, payload: dict) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            path = unquote(urlsplit(self.path).path)
            if path == "/health":
                self._send_json(
                    HTTPStatus.OK,
                    {"status": "ok", "model": "ban-an-model-v2", "articles": supported_articles},
                )
                return

            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            if not rel or "\x00" in rel:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                return

            candidate = os.path.realpath(os.path.join(resolved_static, rel))
            try:
                within = os.path.commonpath([resolved_static, candidate]) == resolved_static
            except ValueError:
                within = False
            if not within or not os.path.isfile(candidate):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                return

            _, ext = os.path.splitext(candidate)
            ctype = _MIME_TYPES.get(ext.lower(), "application/octet-stream")
            with open(candidate, "rb") as f:
                content = f.read()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def do_POST(self) -> None:
            path = urlsplit(self.path).path
            if path != "/assess":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                return

            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_content_length"})
                return

            if length <= 0 or length > MAX_BODY_BYTES:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_body_size"})
                return

            raw_body = self.rfile.read(length)
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_json"})
                return

            if not isinstance(data, dict) or not isinstance(data.get("facts"), str):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "facts_must_be_string"})
                return

            facts = data["facts"]
            if not facts.strip() or len(facts) > MAX_FACTS_CHARS:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "facts_length_out_of_bounds"})
                return

            try:
                result = assess_fn(facts)
            except Exception:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "internal_error"})
                return

            self._send_json(HTTPStatus.OK, result)

    return _ReusableThreadingHTTPServer((host, port), PredBotHandler)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="PredBot sentencing assistant server (ban-an-model-v2)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument(
        "--model", "--data", dest="model",
        default=os.environ.get("PREDBOT_MODEL_DIR") or os.environ.get("PREDBOT_DATA_DIR") or os.path.expanduser("~/data/ban-an-model-v2"),
        help="Path to ban-an-model-v2 directory (or parent data directory containing it)",
    )
    args = ap.parse_args(argv)

    from predbot.engine import ModelEngine

    print(f"Loading ban-an-model-v2 from {args.model} ...", flush=True)
    engine = ModelEngine(args.model)
    httpd = create_server(args.host, args.port, engine.assess_text, quiet=False)
    actual_host, actual_port = httpd.server_address[:2]
    print(f"PredBot ready at http://{actual_host}:{actual_port}/", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
