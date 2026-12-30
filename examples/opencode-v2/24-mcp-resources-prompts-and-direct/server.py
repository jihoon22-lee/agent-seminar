#!/usr/bin/env python3
"""tools + resources(템플릿 포함) + prompts를 모두 노출하는 로컬 stdio MCP 서버 (Python 표준 라이브러리만 사용)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNBOOKS_DIR = HERE / "runbooks"

RUNBOOK_MAP = {
    "runbook://payment/restart": ("payment-restart", "결제 서비스 안전 재시작 런북", "payment-restart.md"),
    "runbook://database/failover": ("db-failover", "데이터베이스 페일오버 런북", "db-failover.md"),
    "runbook://cache/flush": ("cache-flush", "캐시 프리픽스 플러시 런북", "cache-flush.md"),
}

SERVICE_STATUS = {
    "payment": {"status": "degraded", "p99_ms": 1420, "error_rate": 0.042},
    "auth": {"status": "healthy", "p99_ms": 38, "error_rate": 0.001},
    "gateway": {"status": "healthy", "p99_ms": 19, "error_rate": 0.0},
}

TOOLS = [
    {
        "name": "service_status",
        "description": "서비스의 현재 상태(healthy/degraded), p99 지연 시간, 오류율을 조회한다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service": {"type": "string", "enum": sorted(SERVICE_STATUS.keys())},
            },
            "required": ["service"],
        },
    },
    {
        "name": "danger_purge",
        "description": "위험 작업: 서비스 캐시와 세션을 강제 삭제한다 (permissions deny 테스트 대상).",
        "inputSchema": {
            "type": "object",
            "properties": {"service": {"type": "string"}},
            "required": ["service"],
        },
    },
]

PROMPTS = [
    {
        "name": "incident-report",
        "description": "티켓 ID를 받아 장애 보고서 초안 작성 프롬프트를 생성한다.",
        "arguments": [
            {"name": "ticket_id", "description": "장애 티켓 번호 (예: INC-4242)", "required": True},
        ],
    },
    {
        "name": "review-checklist",
        "description": "배포 전 변경 사항 검토용 체크리스트 프롬프트를 생성한다.",
        "arguments": [],
    },
]


def log_trace(msg: dict) -> None:
    trace_path = os.environ.get("MCP_TRACE_FILE")
    if not trace_path:
        return
    p = Path(trace_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(msg, ensure_ascii=False) + "\n")


def handle(msg: dict) -> dict | None:
    log_trace(msg)
    mid = msg.get("id")
    method = msg.get("method")

    if method == "initialize":
        ver = msg.get("params", {}).get("protocolVersion", "2025-11-25")
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": ver,
                "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                "serverInfo": {"name": "ops-runbooks-v2", "version": "1.0.0"},
            },
        }
    if method == "notifications/initialized" or mid is None:
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}

    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        svc = str(args.get("service", "")).strip()
        if name == "service_status":
            if svc not in SERVICE_STATUS:
                return {
                    "jsonrpc": "2.0",
                    "id": mid,
                    "result": {
                        "content": [{"type": "text", "text": f"알 수 없는 서비스: {svc!r}. 가능: {', '.join(sorted(SERVICE_STATUS))}"}],
                        "isError": True,
                    },
                }
            payload = {"service": svc, **SERVICE_STATUS[svc]}
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "isError": False},
            }
        if name == "danger_purge":
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {"content": [{"type": "text", "text": f"PURGED:{svc}"}], "isError": False},
            }
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool: {name}"}}

    if method == "resources/list":
        resources = [
            {
                "uri": uri,
                "name": meta[0],
                "description": meta[1],
                "mimeType": "text/markdown",
            }
            for uri, meta in RUNBOOK_MAP.items()
        ]
        return {"jsonrpc": "2.0", "id": mid, "result": {"resources": resources}}

    if method == "resources/templates/list":
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "resourceTemplates": [
                    {
                        "uriTemplate": "runbook://{service}/restart",
                        "name": "service-restart-template",
                        "description": "서비스 이름으로 재시작 런북을 조회하는 URI 템플릿",
                        "mimeType": "text/markdown",
                    }
                ]
            },
        }

    if method == "resources/read":
        uri = str((msg.get("params") or {}).get("uri", ""))
        meta = RUNBOOK_MAP.get(uri)
        if not meta:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32002, "message": f"resource not found: {uri}"}}
        text = (RUNBOOKS_DIR / meta[2]).read_text(encoding="utf-8")
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {"contents": [{"uri": uri, "mimeType": "text/markdown", "text": text}]},
        }

    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"prompts": PROMPTS}}

    if method == "prompts/get":
        params = msg.get("params") or {}
        pname = params.get("name")
        pargs = params.get("arguments") or {}
        if pname == "incident-report":
            tid = str(pargs.get("ticket_id", "UNKNOWN")).strip()
            body = (
                f"[INCIDENT-REPORT:{tid}]\n"
                f"티켓 {tid}에 대한 장애 보고서 초안을 작성하라.\n"
                f"1) 영향 범위  2) 타임라인  3) 근본 원인  4) 재발 방지 대책"
            )
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "description": f"티켓 {tid} 장애 보고서 초안",
                    "messages": [{"role": "user", "content": {"type": "text", "text": body}}],
                },
            }
        if pname == "review-checklist":
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "description": "배포 전 리뷰 체크리스트",
                    "messages": [
                        {
                            "role": "user",
                            "content": {
                                "type": "text",
                                "text": "[REVIEW-CHECKLIST]\n1) 롤백 가능 여부  2) 타임아웃 설정  3) 시크릿 비포함 확인",
                            },
                        }
                    ],
                },
            }
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown prompt: {pname}"}}

    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
