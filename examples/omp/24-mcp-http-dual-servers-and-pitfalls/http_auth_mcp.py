"""로컬 stdlib Streamable HTTP MCP 서버 (Bearer 인증 헤더 검증 포함, Python 표준 라이브러리 전용)."""
from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

RUNBOOKS = {
    "payment-timeout": {
        "id": "payment-timeout",
        "owner": "payments-oncall",
        "steps": ["1) PG 응답 지연 확인", "2) requests timeout=3.0 강제", "3) 서킷브레이커 임계치 점검"],
    },
    "billing-fullscan": {
        "id": "billing-fullscan",
        "owner": "billing-oncall",
        "steps": ["1) EXPLAIN QUERY PLAN 확인", "2) SELECT * 제거 및 인덱스 추가"],
    },
}

TOOLS = [
    {
        "name": "service_health",
        "description": "지정 서비스의 실시간 헬스 상태를 조회합니다(Bearer 인증 필수).",
        "inputSchema": {
            "type": "object",
            "properties": {"service": {"type": "string"}},
            "required": ["service"],
        },
    },
    {
        "name": "lookup_runbook",
        "description": "장애 대응 런북을 조회합니다. 없는 ID는 가능한 ID 목록과 함께 isError:true를 반환합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string"}},
            "required": ["id"],
        },
    },
]


class RunbookHttpMcpServer:
    """컨텍스트 매니저로 사용할 수 있는 로컬 Streamable HTTP MCP 서버."""

    def __init__(self, expected_token: str, host: str = "127.0.0.1", port: int = 0):
        self.expected_token = expected_token
        self.seen_auth_headers: list[str] = []
        self.rejected_count = 0
        self._lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                auth = self.headers.get("Authorization", "")
                with outer._lock:
                    outer.seen_auth_headers.append(auth)
                if auth != f"Bearer {outer.expected_token}":
                    with outer._lock:
                        outer.rejected_count += 1
                    body = json.dumps({"error": "unauthorized", "detail": "Invalid or missing Bearer token"}).encode("utf-8")
                    self.send_response(401)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length else b"{}"
                msg = json.loads(raw.decode("utf-8", errors="replace"))
                mid = msg.get("id")
                method = msg.get("method")
                if method == "notifications/initialized" or mid is None:
                    self.send_response(202)
                    self.end_headers()
                    return

                res = outer._dispatch(method, msg.get("params") or {})
                payload = json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args: Any) -> None:  # noqa: ARG002
                pass

        self.server = ThreadingHTTPServer((host, port), Handler)
        self.host, self.port = self.server.server_address
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/mcp"

    def _dispatch(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if method == "initialize":
            return {
                "protocolVersion": params.get("protocolVersion", "2025-03-26"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "runbooks", "version": "1.0.0"},
            }
        if method == "tools/list":
            return {"tools": TOOLS}
        if method == "tools/call":
            name = params.get("name", "")
            args = params.get("arguments") or {}
            if name == "service_health":
                svc = str(args.get("service", "unknown"))
                data = {"service": svc, "status": "degraded" if svc == "payment" else "healthy", "auth": "bearer-verified"}
                return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}], "isError": False}
            if name == "lookup_runbook":
                rid = str(args.get("id", ""))
                rb = RUNBOOKS.get(rid)
                if not rb:
                    return {
                        "content": [{"type": "text", "text": f"런북 '{rid}' 없음. 사용 가능: {sorted(RUNBOOKS)}"}],
                        "isError": True,
                    }
                return {"content": [{"type": "text", "text": json.dumps(rb, ensure_ascii=False)}], "isError": False}
            return {"content": [{"type": "text", "text": f"알 수 없는 도구: {name}"}], "isError": True}
        return {}

    def __enter__(self) -> "RunbookHttpMcpServer":
        self.thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.server.shutdown()
        self.server.server_close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Run standalone Bearer-authenticated Streamable HTTP MCP server")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--token", default="demo-bearer-token")
    args = ap.parse_args()
    srv = RunbookHttpMcpServer(expected_token=args.token, port=args.port)
    print(f"Listening on {srv.url} (Bearer {args.token})", flush=True)
    try:
        srv.server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server.server_close()


if __name__ == "__main__":
    main()
