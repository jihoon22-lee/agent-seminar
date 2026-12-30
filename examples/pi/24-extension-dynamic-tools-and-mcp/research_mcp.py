#!/usr/bin/env python3
"""리서치 단계 전용 읽기 전용 stdio MCP 서버 (research_kb) — PI-24 동적 MCP 등록/해제 검증용."""
from __future__ import annotations

import json
import sys
from typing import Any

SPECS: dict[str, dict[str, Any]] = {
    "auth-flow": {
        "topic": "auth-flow",
        "owner": "platform-security",
        "summary": "OAuth2 PKCE + 15분 단기 액세스 토큰 + Redis 세션 회전 규격",
        "guardrails": ["timeout=3.0 필수", "bare except 금지", "토큰 로그 마스킹"],
    },
    "payment-retry": {
        "topic": "payment-retry",
        "owner": "payments-core",
        "summary": "Idempotency-Key 기반 지수 백오프 재시도(최대 3회, 총 예산 5초)",
        "guardrails": ["비멱등 POST 무작정 재시도 금지", "서킷 브레이커 5xx 임계치 20%"],
    },
}

RO = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_docs",
        "description": "리서치 단계 아키텍처 문서 목록과 요약 키워드를 검색한다.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
        },
        "annotations": RO,
    },
    {
        "name": "get_spec",
        "description": "주제(topic)별 상세 아키텍처 스펙과 가드레일을 조회한다.",
        "inputSchema": {
            "type": "object",
            "properties": {"topic": {"type": "string", "enum": ["auth-flow", "payment-retry"]}},
            "required": ["topic"],
        },
        "annotations": RO,
    },
]


def _ok(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "structuredContent": payload,
        "isError": False,
    }


def _err(msg: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": msg}], "isError": True}


def handle(msg: dict[str, Any]) -> dict[str, Any] | None:
    mid = msg.get("id")
    method = msg.get("method")
    if method == "initialize":
        ver = (msg.get("params") or {}).get("protocolVersion", "2025-11-25")
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": ver,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "research-kb-mcp", "version": "1.0.0"},
                "instructions": "Read-only architecture specification server available only during research phase.",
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
        if name == "search_docs":
            q = str(args.get("query", "")).lower()
            matched = [
                {"topic": k, "owner": v["owner"], "summary": v["summary"]}
                for k, v in SPECS.items()
                if not q or q in k or q in v["summary"].lower()
            ]
            return {"jsonrpc": "2.0", "id": mid, "result": _ok({"phase": "research", "matches": matched})}
        if name == "get_spec":
            topic = str(args.get("topic", ""))
            spec = SPECS.get(topic)
            if spec is None:
                return {"jsonrpc": "2.0", "id": mid, "result": _err(f"Unknown spec topic: {topic}")}
            return {"jsonrpc": "2.0", "id": mid, "result": _ok({"phase": "research", "spec": spec})}
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool: {name}"}}
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
