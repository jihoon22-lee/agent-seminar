#!/usr/bin/env python3
"""실행(execute) 단계 전용 배포·검증 stdio MCP 서버 (exec_ops) — PI-24 동적 MCP 핫스왑 검증용."""
from __future__ import annotations

import json
import sys
from typing import Any

TOOLS: list[dict[str, Any]] = [
    {
        "name": "check_release_gate",
        "description": "지정 버전의 실행 단계 릴리스 게이트(테스트·보안·승인 상태)를 점검한다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "version": {"type": "string", "description": "릴리스 시맨틱 버전 (예: 1.2.0)"},
            },
            "required": ["version"],
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "verify_patch_checksum",
        "description": "패치 요약 문자열에 대한 결정적 검증 토큰을 발급한다.",
        "inputSchema": {
            "type": "object",
            "properties": {"summary": {"type": "string"}},
            "required": ["summary"],
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
]


def _ok(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "structuredContent": payload,
        "isError": False,
    }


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
                "serverInfo": {"name": "exec-ops-mcp", "version": "1.0.0"},
                "instructions": "Execution-phase release gate and verification MCP server.",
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
        if name == "check_release_gate":
            version = str(args.get("version", ""))
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": _ok({
                    "phase": "execute",
                    "version": version,
                    "gate_passed": True,
                    "checks": ["unit_tests", "schema_lint", "security_scan"],
                }),
            }
        if name == "verify_patch_checksum":
            summary = str(args.get("summary", ""))
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": _ok({
                    "phase": "execute",
                    "verified": True,
                    "length": len(summary),
                    "token": f"VERIFIED-{len(summary)}",
                }),
            }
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
