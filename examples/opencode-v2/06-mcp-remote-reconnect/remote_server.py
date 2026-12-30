"""원격 Streamable HTTP MCP 서버 (Bearer 토큰 인증, Python 표준 라이브러리만 사용)."""
from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

EXPECTED_TOKEN = os.environ.get("TEAM_MCP_TOKEN", "demo-secret-token")
BOOT_ID = os.environ.get("SERVER_BOOT_ID", "boot-1")


class StreamableMcpHandler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        self.send_response(405)
        self.end_headers()

    def do_DELETE(self) -> None:  # noqa: N802
        self.send_response(204)
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        auth = self.headers.get("Authorization", "")
        if auth != f"Bearer {EXPECTED_TOKEN}":
            self._send_json(401, {"error": "unauthorized"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        msg = json.loads(self.rfile.read(length).decode("utf-8"))
        mid = msg.get("id")
        method = msg.get("method")
        if method == "initialize":
            ver = msg.get("params", {}).get("protocolVersion", "2025-11-25")
            self._send_json(200, {"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": ver,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "team-remote", "version": "2.0"},
            }})
            return
        if method == "notifications/initialized" or mid is None:
            self.send_response(202)
            self.end_headers()
            return
        if method == "tools/list":
            self._send_json(200, {"jsonrpc": "2.0", "id": mid, "result": {"tools": [
                {
                    "name": "service_health",
                    "description": "팀 원격 서비스의 상태와 현재 서버 인스턴스 ID를 반환한다.",
                    "inputSchema": {"type": "object", "properties": {}},
                }
            ]}})
            return
        if method == "tools/call":
            self._send_json(200, {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": f"healthy (instance={BOOT_ID})"}],
                "isError": False,
            }})
            return
        self._send_json(200, {"jsonrpc": "2.0", "id": mid, "result": {}})

    def log_message(self, *args) -> None:  # noqa: ARG002
        pass


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 3927
    server = ThreadingHTTPServer(("127.0.0.1", port), StreamableMcpHandler)
    print(f"remote MCP listening on http://127.0.0.1:{port}/mcp (boot={BOOT_ID})", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
