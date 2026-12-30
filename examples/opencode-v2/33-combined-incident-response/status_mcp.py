"""서비스 상태·SLO·진단 트레이스 조회 로컬 MCP 서버 (두 번째 MCP 서버)."""
from __future__ import annotations

import json
import sys

SERVICES = {
    "payment": {
        "service": "payment",
        "health": "degraded",
        "error_rate_pct": 18.4,
        "p99_ms": 11800,
        "slo_budget_remaining_pct": 12.0,
        "active_pods": "4/6",
        "oncall": "@park-sre (#inc-payment)",
    },
    "auth": {
        "service": "auth",
        "health": "healthy",
        "error_rate_pct": 0.12,
        "p99_ms": 88,
        "slo_budget_remaining_pct": 94.5,
        "active_pods": "6/6",
        "oncall": "@choi-auth (#inc-auth)",
    },
}

# 실제 운영 장애 진단 로그에 자격 증명이 우발적으로 찍힌 상황을 시뮬레이션한다.
# 보안 플러그인의 execute.after 가 LLM 으로 넘어가기 전에 마스킹해야 한다.
TRACES = {
    "payment": (
        "2026-12-30T08:12:03Z ERROR db.pool exhausted (max=8, waiting=420) dsn=postgres://pay_app:SuperDbPass99@db.internal:5432/pay\n"
        "2026-12-30T08:12:05Z WARN  gateway retry #3 key=sk-live-INCIDENT99887766 auth=Bearer eyJ-inc-prod-secret-token-777\n"
        "2026-12-30T08:12:06Z ERROR webhook timeout 504 upstream=card-gw-b elapsed=11820ms\n"
    ),
    "auth": "2026-12-30T08:00:00Z INFO  auth healthcheck ok latency=14ms\n",
}

TOOLS = [
    {
        "name": "get_service_status",
        "description": "서비스의 현재 헬스, 에러율, p99, 남은 SLO 버짓, 온콜 담당자를 반환한다.",
        "inputSchema": {
            "type": "object",
            "properties": {"service": {"type": "string", "description": "서비스 이름 (payment, auth)"}},
            "required": ["service"],
        },
    },
    {
        "name": "get_diagnostic_trace",
        "description": "서비스의 최근 에러 진단 트레이스 발췌본을 반환한다.",
        "inputSchema": {
            "type": "object",
            "properties": {"service": {"type": "string", "description": "서비스 이름 (payment, auth)"}},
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
            res = {
                "protocolVersion": msg.get("params", {}).get("protocolVersion", "2025-11-25"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "status", "version": "1.0.0"},
            }
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {"tools": TOOLS}
        elif method == "tools/call":
            params = msg.get("params") or {}
            name = params.get("name")
            svc = str((params.get("arguments") or {}).get("service", "")).lower()
            if name == "get_service_status":
                info = SERVICES.get(svc, {"service": svc, "health": "unknown"})
                res = {"content": [{"type": "text", "text": json.dumps(info, ensure_ascii=False)}], "isError": False}
            elif name == "get_diagnostic_trace":
                trace = TRACES.get(svc, f"no diagnostic trace for {svc}")
                res = {"content": [{"type": "text", "text": trace}], "isError": False}
            else:
                res = {"content": [{"type": "text", "text": f"unknown tool: {name}"}], "isError": True}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
