"""로그·분산 트레이스 조회용 stdio MCP 서버 (PI-34 Dual MCP: logs)."""
from __future__ import annotations

import json
import sys

ERROR_LOGS = {
    "payment-gateway": [
        {
            "timestamp": "2026-12-30T09:14:02Z",
            "level": "ERROR",
            "service": "payment-gateway",
            "trace_id": "tr-9042",
            "message": "Upstream card-processor timeout using key sk-live-ProdStripeKey987654",
            "status": 504,
        },
        {
            "timestamp": "2026-12-30T09:14:05Z",
            "level": "ERROR",
            "service": "payment-gateway",
            "trace_id": "tr-9043",
            "message": "Circuit breaker opened after 504 burst",
            "status": 503,
        },
    ]
}

TRACES = {
    "tr-9042": {
        "trace_id": "tr-9042",
        "root_span": "POST /v1/charges",
        "duration_ms": 1842,
        "auth_header": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJzdmMtcGF5In0.DeadBeefSignature99",
        "failing_hop": "redis-lock-acquire -> card-processor-eu",
    }
}

TOOLS = [
    {
        "name": "search_errors",
        "description": "서비스의 최근 에러 로그 목록을 조회한다.",
        "inputSchema": {
            "type": "object",
            "properties": {"service": {"type": "string"}},
            "required": ["service"],
        },
    },
    {
        "name": "get_trace",
        "description": "trace_id로 분산 트레이스 상세 스팬을 조회한다.",
        "inputSchema": {
            "type": "object",
            "properties": {"trace_id": {"type": "string"}},
            "required": ["trace_id"],
        },
    },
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
            ver = msg.get("params", {}).get("protocolVersion", "2025-11-25")
            res = {"protocolVersion": ver, "capabilities": {"tools": {}}, "serverInfo": {"name": "logs", "version": "1.0"}}
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {"tools": TOOLS}
        elif method == "tools/call":
            name = msg.get("params", {}).get("name")
            args = msg.get("params", {}).get("arguments") or {}
            if name == "search_errors":
                payload = ERROR_LOGS.get(str(args.get("service", "")), [])
            elif name == "get_trace":
                payload = TRACES.get(str(args.get("trace_id", "")), {"error": "trace_not_found"})
            else:
                payload = {"error": f"unknown tool: {name}"}
            res = {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "isError": False}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
