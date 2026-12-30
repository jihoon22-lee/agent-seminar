"""팀 장애 티켓 조회 로컬 MCP 서버 (V2-10 종합 예제)."""
from __future__ import annotations

import json
import sys

TICKETS = [
    {"id": "INC-401", "service": "payment", "severity": "P1", "summary": "결제 웹훅 타임아웃 급증 (p99 12s)"},
    {"id": "INC-402", "service": "auth", "severity": "P2", "summary": "리프레시 토큰 간헐적 401"},
]


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        mid = msg.get("id")
        method = msg.get("method")
        if method == "initialize":
            res = {"protocolVersion": msg.get("params", {}).get("protocolVersion", "2025-11-25"),
                   "capabilities": {"tools": {}}, "serverInfo": {"name": "tickets", "version": "1.0"}}
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {"tools": [{
                "name": "list_open",
                "description": "열려 있는 장애 티켓 목록을 서비스별로 필터링해 반환한다.",
                "inputSchema": {"type": "object", "properties": {"service": {"type": "string"}}},
            }]}
        elif method == "tools/call":
            svc = (msg.get("params", {}).get("arguments") or {}).get("service")
            rows = [t for t in TICKETS if not svc or t["service"] == svc]
            res = {"content": [{"type": "text", "text": json.dumps(rows, ensure_ascii=False)}], "isError": False}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
