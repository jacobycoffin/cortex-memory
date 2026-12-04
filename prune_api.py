"""Loopback-only HTTP surface for cascade prune.

Authentication is mandatory: the bearer token is read from
``CORTEX_PRUNE_TOKEN`` (or ``--token-env``) at request time, so rotating the
environment value rotates the API.  Every endpoint is preview-only by default;
``apply`` additionally requires the server to be started with
``--allow-apply`` *and* an explicit ``{"apply": true}`` in the request body.
A server with no token configured refuses to start rather than run open.
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from .cascade_prune import apply as apply_prune
from .cascade_prune import preview as preview_prune
from .store import CortexStore

MAX_BODY_BYTES = 1_048_576
DEFAULT_HOST = "127.0.0.1"


def _bearer(header: str | None) -> str:
    value = str(header or "").strip()
    scheme, _, token = value.partition(" ")
    if scheme.casefold() != "bearer" or not token:
        return ""
    return token.strip()


def make_handler(store: CortexStore, *, token_env: str, allow_apply: bool) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "cortex-cascade-prune/1"
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002,A003 - stdlib API
            sys.stderr.write("cascade-prune: " + (format % args) + "\n")

        def _json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
            self.send_response(int(status))
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self) -> bool:
            expected = os.environ.get(token_env, "")
            presented = _bearer(self.headers.get("Authorization"))
            if not expected or not presented:
                return False
            return hmac.compare_digest(expected, presented)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY_BYTES:
                raise ValueError("request body is missing or too large")
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("request body must be JSON") from exc
            if not isinstance(payload, dict):
                raise ValueError("request body must be a JSON object")
            return payload

        def do_GET(self) -> None:  # noqa: N802 - stdlib handler API
            path = urlparse(self.path).path
            if not self._authorized():
                self._json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
                return
            if path == "/healthz":
                self._json(
                    HTTPStatus.OK,
                    {"ok": True, "apply_enabled": allow_apply, "policy": "cascade_prune_v1"},
                )
                return
            self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self) -> None:  # noqa: N802 - stdlib handler API
            path = urlparse(self.path).path
            if not self._authorized():
                self._json(HTTPStatus.UNAUTHORIZED, {"error": "unauthorized"})
                return
            try:
                body = self._read_json()
                memory_id = body.get("memory_id") or body.get("id")
                if not isinstance(memory_id, str) or not memory_id.strip():
                    raise ValueError("memory_id is required")
                if path == "/v1/prune/preview":
                    result = preview_prune(
                        store,
                        memory_id.strip(),
                        limit=int(body.get("limit") or 0),
                    )
                    self._json(HTTPStatus.OK, result)
                    return
                if path == "/v1/prune/apply":
                    if not allow_apply:
                        self._json(
                            HTTPStatus.FORBIDDEN,
                            {"error": "apply is disabled; start the server with --allow-apply"},
                        )
                        return
                    if body.get("apply") is not True:
                        self._json(
                            HTTPStatus.BAD_REQUEST,
                            {"error": 'apply endpoint requires an explicit {"apply": true}'},
                        )
                        return
                    approved = body.get("approved")
                    if approved is not None and (
                        not isinstance(approved, list) or not all(isinstance(v, str) for v in approved)
                    ):
                        raise ValueError("approved must be a list of memory ids")
                    result = apply_prune(
                        store,
                        memory_id.strip(),
                        approved=approved,
                        actor=str(body.get("actor") or "prune-api"),
                        run_id=body.get("run_id"),
                    )
                    self._json(HTTPStatus.OK, result)
                    return
                self._json(HTTPStatus.NOT_FOUND, {"error": "not found"})
            except ValueError as exc:
                self._json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001 - the API must not leak a traceback
                self._json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"{type(exc).__name__}: {str(exc)[:300]}"},
                )

    return Handler


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cascade prune preview/apply API (loopback only)")
    parser.add_argument("--db", required=True, help="path to a Cortex database (use a copy, not the live DB)")
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--allow-apply", action="store_true", help="enable the apply endpoint")
    parser.add_argument("--token-env", default="CORTEX_PRUNE_TOKEN")
    args = parser.parse_args(argv)

    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        parser.error("cascade prune API binds loopback only")
    if not os.environ.get(args.token_env):
        parser.error(f"{args.token_env} must be set; the API never starts unauthenticated")

    store = CortexStore(args.db)
    handler = make_handler(store, token_env=args.token_env, allow_apply=bool(args.allow_apply))
    server = ThreadingHTTPServer((args.host, args.port), handler)
    sys.stderr.write(
        f"cascade-prune listening on http://{args.host}:{server.server_port} "
        f"(apply={'on' if args.allow_apply else 'off'})\n"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
