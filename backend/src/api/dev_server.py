"""Standard-library HTTP server for local browser development."""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .router import ApiRouter


def _make_handler(router: ApiRouter) -> type[BaseHTTPRequestHandler]:
    class DevApiHandler(BaseHTTPRequestHandler):
        server_version = "ShaadiSenseDev/1.0"

        def _send(self, status: int, payload: Any) -> None:
            content = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()
            if content:
                self.wfile.write(content)

        def _body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            if not length:
                return {}
            raw = self.rfile.read(length).decode("utf-8")
            parsed = json.loads(raw or "{}")
            if not isinstance(parsed, dict):
                raise ValueError("Request body must be a JSON object")
            return parsed

        def do_OPTIONS(self) -> None:  # noqa: N802
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            status, payload = router.handle("GET", self.path)
            self._send(status, payload)

        def do_POST(self) -> None:  # noqa: N802
            try:
                body = self._body()
            except (ValueError, UnicodeDecodeError) as exc:
                self._send(400, {"success": False, "error": f"Invalid JSON body: {exc}"})
                return
            status, payload = router.handle("POST", self.path, body)
            self._send(status, payload)

        def log_message(self, format: str, *args: Any) -> None:
            print(f"[dev-api] {format % args}")

    return DevApiHandler


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    router = ApiRouter()
    server = ThreadingHTTPServer(("127.0.0.1", port), _make_handler(router))
    print(f"ShaadiSense dev API listening on http://127.0.0.1:{port}/api")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dev API.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
