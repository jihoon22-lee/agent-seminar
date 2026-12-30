#!/usr/bin/env python3
"""경량 Streamable HTTP MCP 서버 (Python 표준 라이브러리만 사용).

지원 프로토콜(MCP Streamable HTTP):
- POST /mcp : initialize, notifications/initialized, ping,
              tools/list, tools/call,
              resources/list, resources/templates/list, resources/read
- DELETE /mcp : 세션 종료 (Mcp-Session-Id 해제)
- Authorization: Bearer <token> 헤더 검증 (미일치 시 HTTP 401 반환)
- Mcp-Session-Id 세션 관리 및 재시작(boot_id 증가) 시 만료 세션 HTTP 404 반환

CLI 실행 예:
    python3 http_mcp_server.py --port 8765 --token demo-secret
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable

METRICS: dict[str, dict[str, Any]] = {
    "payment": {"latency_p99": 482.5, "error_rate": 0.042, "rps": 1340},
    "auth": {"latency_p99": 128.0, "error_rate": 0.004, "rps": 3120},
    "gateway": {"latency_p99": 34.2, "error_rate": 0.001, "rps": 8950},
}

RESOURCES: dict[str, dict[str, str]] = {
    "ops://runbooks/payment-timeout": {
        "uri": "ops://runbooks/payment-timeout",
        "name": "payment-timeout-runbook",
        "description": "결제 게이트웨이 타임아웃 장애 대응 런북",
        "mimeType": "text/markdown",
        "text": (
            "# Payment Timeout Runbook\n\n"
            "1. `query_metric(service='payment', metric='latency_p99')`로 p99 지연(>300ms) 확인\n"
            "2. PG 호출 클라이언트에 `timeout=3.0` 및 서킷 브레이커 상태 점검\n"
            "3. 워커 풀 고갈 시 read-only fallback 플래그(`PG_FALLBACK=1`) 활성화\n"
        ),
    },
    "ops://config/slo.json": {
        "uri": "ops://config/slo.json",
        "name": "slo-targets",
        "description": "핵심 서비스별 p99 지연 및 오류율 SLO 목표치",
        "mimeType": "application/json",
        "text": json.dumps(
            {
                "payment": {"p99_ms_max": 300, "error_rate_max": 0.01},
                "auth": {"p99_ms_max": 150, "error_rate_max": 0.005},
                "gateway": {"p99_ms_max": 50, "error_rate_max": 0.002},
            },
            ensure_ascii=False,
            indent=2,
        ),
    },
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "server_status",
        "description": "HTTP MCP 서버의 현재 boot_id, 활성 세션 ID, 누적 호출 수를 반환한다.",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "query_metric",
        "description": "서비스별 실시간 메트릭(latency_p99, error_rate, rps)을 조회한다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service": {"type": "string", "enum": ["payment", "auth", "gateway"]},
                "metric": {"type": "string", "enum": ["latency_p99", "error_rate", "rps"]},
            },
            "required": ["service", "metric"],
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
]


class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def handle_error(self, request: Any, client_address: Any) -> None:
        # 클라이언트가 프로세스 종료 시 keep-alive 소켓을 닫을 때 발생하는 정상 오류는 무시
        exc_type = None
        try:
            import sys

            exc_type = sys.exc_info()[0]
        except Exception:  # noqa: BLE001
            pass
        if exc_type in (ConnectionResetError, BrokenPipeError, ConnectionAbortedError):
            return
        super().handle_error(request, client_address)


class StreamableHttpMcpServer:
    """재시작(boot_id 증가) 및 세션 만료 시뮬레이션을 지원하는 로컬 Streamable HTTP MCP 서버."""

    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = 0,
        token: str | None = None,
        boot_id: int = 1,
        on_after_tool_call: Callable[[str, int], None] | None = None,
    ) -> None:
        self.host = host
        self.requested_port = port
        self.port = port
        self.token = token
        self.boot_id = boot_id
        self.on_after_tool_call = on_after_tool_call

        self._lock = threading.Lock()
        self._sessions: set[str] = set()
        self._sid_seq = 0
        self.initialize_count = 0
        self.tool_call_count = 0
        self.resource_read_count = 0
        self.unauthorized_count = 0
        self.expired_session_count = 0

        self._httpd: _ReusableThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/mcp"

    def _build_handler(self) -> type[BaseHTTPRequestHandler]:
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                pass

            def _write_json(
                self,
                status: int,
                payload: dict[str, Any] | None,
                headers: dict[str, str] | None = None,
            ) -> None:
                body = b"" if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.close_connection = True
                self.send_response(status)
                if payload is not None:
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                if body:
                    self.wfile.write(body)
                self.wfile.flush()

            def _check_auth(self) -> bool:
                if not outer.token:
                    return True
                auth = self.headers.get("Authorization", "")
                if auth == f"Bearer {outer.token}":
                    return True
                with outer._lock:
                    outer.unauthorized_count += 1
                self._write_json(
                    401,
                    {"error": "unauthorized", "message": "Valid Bearer token required"},
                    headers={"WWW-Authenticate": 'Bearer realm="ops-http-mcp"'},
                )
                return False

            def do_GET(self) -> None:  # noqa: N802
                if self.path != "/mcp":
                    self._write_json(404, {"error": "not_found"})
                    return
                if not self._check_auth():
                    return
                self._write_json(405, {"error": "method_not_allowed"})

            def do_DELETE(self) -> None:  # noqa: N802
                if self.path != "/mcp":
                    self._write_json(404, {"error": "not_found"})
                    return
                if not self._check_auth():
                    return
                sid = self.headers.get("Mcp-Session-Id")
                if sid:
                    with outer._lock:
                        outer._sessions.discard(sid)
                self._write_json(204, None)

            def do_POST(self) -> None:  # noqa: N802
                if self.path != "/mcp":
                    self._write_json(404, {"error": "not_found"})
                    return
                if not self._check_auth():
                    return

                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length else b"{}"
                try:
                    msg = json.loads(raw.decode("utf-8", errors="replace"))
                except json.JSONDecodeError:
                    self._write_json(
                        400,
                        {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}},
                    )
                    return

                method = msg.get("method")
                mid = msg.get("id")
                incoming_sid = self.headers.get("Mcp-Session-Id")

                # 재시작 등으로 서버 메모리의 세션이 사라졌을 때 표준 HTTP 404 반환 -> 클라이언트가 재초기화
                if method != "initialize" and incoming_sid:
                    with outer._lock:
                        known = incoming_sid in outer._sessions
                        if not known:
                            outer.expired_session_count += 1
                    if not known:
                        self._write_json(
                            404,
                            {
                                "jsonrpc": "2.0",
                                "id": mid,
                                "error": {
                                    "code": -32001,
                                    "message": f"Session {incoming_sid} expired after server restart",
                                },
                            },
                        )
                        return

                if method == "initialize":
                    ver = (msg.get("params") or {}).get("protocolVersion", "2025-11-25")
                    with outer._lock:
                        outer._sid_seq += 1
                        outer.initialize_count += 1
                        sid = f"boot{outer.boot_id}-s{outer._sid_seq}"
                        outer._sessions.add(sid)
                    self._write_json(
                        200,
                        {
                            "jsonrpc": "2.0",
                            "id": mid,
                            "result": {
                                "protocolVersion": ver,
                                "capabilities": {
                                    "tools": {"listChanged": False},
                                    "resources": {"subscribe": False, "listChanged": False},
                                },
                                "serverInfo": {"name": "ops-http-mcp", "version": "1.0.0"},
                                "instructions": "Operational telemetry and runbook Streamable HTTP MCP server.",
                            },
                        },
                        headers={"Mcp-Session-Id": sid},
                    )
                    return

                if method == "notifications/initialized" or mid is None:
                    hdrs = {"Mcp-Session-Id": incoming_sid} if incoming_sid else {}
                    self._write_json(202, None, headers=hdrs)
                    return

                resp_headers = {"Mcp-Session-Id": incoming_sid} if incoming_sid else {}

                if method == "ping":
                    self._write_json(200, {"jsonrpc": "2.0", "id": mid, "result": {}}, headers=resp_headers)
                    return

                if method == "tools/list":
                    self._write_json(
                        200,
                        {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}},
                        headers=resp_headers,
                    )
                    return

                if method == "tools/call":
                    params = msg.get("params") or {}
                    tname = params.get("name")
                    targs = params.get("arguments") or {}
                    with outer._lock:
                        outer.tool_call_count += 1
                        call_no = outer.tool_call_count
                        cur_boot = outer.boot_id

                    if tname == "server_status":
                        data = {
                            "status": "healthy",
                            "boot_id": cur_boot,
                            "session_id": incoming_sid or "stateless",
                            "tool_call_count": call_no,
                        }
                        result = {
                            "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                            "structuredContent": data,
                            "isError": False,
                        }
                    elif tname == "query_metric":
                        svc = targs.get("service")
                        metric = targs.get("metric")
                        if svc not in METRICS or metric not in METRICS[svc]:
                            result = {
                                "content": [
                                    {
                                        "type": "text",
                                        "text": f"Invalid service/metric: service={svc!r}, metric={metric!r}",
                                    }
                                ],
                                "isError": True,
                            }
                        else:
                            val = METRICS[svc][metric]
                            data = {
                                "service": svc,
                                "metric": metric,
                                "value": val,
                                "boot_id": cur_boot,
                            }
                            result = {
                                "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                                "structuredContent": data,
                                "isError": False,
                            }
                    else:
                        self._write_json(
                            200,
                            {
                                "jsonrpc": "2.0",
                                "id": mid,
                                "error": {"code": -32602, "message": f"Unknown tool: {tname}"},
                            },
                            headers=resp_headers,
                        )
                        return

                    self._write_json(
                        200,
                        {"jsonrpc": "2.0", "id": mid, "result": result},
                        headers=resp_headers,
                    )
                    if outer.on_after_tool_call is not None:
                        outer.on_after_tool_call(str(tname), call_no)
                    return

                if method == "resources/list":
                    items = [
                        {
                            "uri": r["uri"],
                            "name": r["name"],
                            "description": r["description"],
                            "mimeType": r["mimeType"],
                        }
                        for r in RESOURCES.values()
                    ]
                    self._write_json(
                        200,
                        {"jsonrpc": "2.0", "id": mid, "result": {"resources": items}},
                        headers=resp_headers,
                    )
                    return

                if method == "resources/templates/list":
                    self._write_json(
                        200,
                        {"jsonrpc": "2.0", "id": mid, "result": {"resourceTemplates": []}},
                        headers=resp_headers,
                    )
                    return

                if method == "resources/read":
                    uri = (msg.get("params") or {}).get("uri", "")
                    res = RESOURCES.get(uri)
                    if res is None:
                        self._write_json(
                            200,
                            {
                                "jsonrpc": "2.0",
                                "id": mid,
                                "error": {"code": -32002, "message": f"Resource not found: {uri}"},
                            },
                            headers=resp_headers,
                        )
                        return
                    with outer._lock:
                        outer.resource_read_count += 1
                    self._write_json(
                        200,
                        {
                            "jsonrpc": "2.0",
                            "id": mid,
                            "result": {
                                "contents": [
                                    {
                                        "uri": res["uri"],
                                        "mimeType": res["mimeType"],
                                        "text": res["text"],
                                    }
                                ]
                            },
                        },
                        headers=resp_headers,
                    )
                    return

                self._write_json(
                    200,
                    {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}},
                    headers=resp_headers,
                )

        return Handler

    def start(self) -> None:
        self._httpd = _ReusableThreadingHTTPServer((self.host, self.requested_port), self._build_handler())
        self.port = self._httpd.server_address[1]
        self.requested_port = self.port
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            kwargs={"poll_interval": 0.02},
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None

    def rotate_boot(self) -> int:
        """무중단 롤링 재기동을 재현: 소켓은 유지한 채 boot_id를 증가시키고 기존 Mcp-Session-Id를 모두 만료시킨다."""
        with self._lock:
            self.boot_id += 1
            self._sessions.clear()
            return self.boot_id

    def restart(self) -> int:
        """소켓을 닫았다가 동일 포트로 다시 열어 전체 프로세스 재기동(세션 초기화 + boot_id 증가)을 재현한다."""
        self.stop()
        with self._lock:
            self.boot_id += 1
            self._sessions.clear()
            new_boot = self.boot_id
        self.start()
        return new_boot

    def __enter__(self) -> "StreamableHttpMcpServer":
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="Local Streamable HTTP MCP server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--token", default=None, help="Required Bearer token (optional)")
    parser.add_argument("--boot-id", type=int, default=1)
    parser.add_argument("--ready-file", default=None, help="Write JSON bind info to this path")
    args = parser.parse_args()

    srv = StreamableHttpMcpServer(host=args.host, port=args.port, token=args.token, boot_id=args.boot_id)
    srv.start()
    info = {"host": srv.host, "port": srv.port, "url": srv.url, "boot_id": srv.boot_id}
    if args.ready_file:
        Path(args.ready_file).write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(info, ensure_ascii=False), flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        srv.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
