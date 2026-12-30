"""에러율·지연시간 텔레메트리 조회용 stdio MCP 서버 (PI-34 Dual MCP: metrics)."""
from __future__ import annotations

import json
import sys

ERROR_RATES = {
    "payment-gateway": {
        "service": "payment-gateway",
        "window": "5m",
        "error_rate_pct": 14.8,
        "baseline_pct": 0.2,
        "status_5xx_count": 412,
    }
}

LATENCIES = {
    "payment-gateway": {
        "service": "payment-gateway",
        "window": "5m",
        "p50_ms": 145,
        "p95_ms": 980,
        "p99_ms": 1840,
        "slo_p99_ms": 400,
    }
}

TOOLS = [
    {
        "name": "get_error_rate",
        "description": "서비스의 최근 5분 5xx 에러율과 기준선을 조회한다.",
        "inputSchema": {
            "type": "object",
            "properties": {"service": {"type": "string"}},
            "required": ["service"],
        },
    },
    {
        "name": "get_latency",
        "description": "서비스의 최근 5분 p50/p95/p99 지연시간(ms)과 SLO를 조회한다.",
        "inputSchema": {
            "type": "object",
            "properties": {"service": {"type": "string"}},
            "required": ["service"],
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
            res = {"protocolVersion": ver, "capabilities": {"tools": {}}, "serverInfo": {"name": "metrics", "version": "1.0"}}
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {"tools": TOOLS}
        elif method == "tools/call":
            name = msg.get("params", {}).get("name")
            args = msg.get("params", {}).get("arguments") or {}
            svc = str(args.get("service", ""))
            if name == "get_error_rate":
                payload = ERROR_RATES.get(svc, {"error": "unknown_service"})
            elif name == "get_latency":
                payload = LATENCIES.get(svc, {"error": "unknown_service"})
            else:
                payload = {"error": f"unknown tool: {name}"}
            res = {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "isError": False}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
