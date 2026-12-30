#!/usr/bin/env python3
"""모범 구현 stdio MCP 서버 — 모든 디버그 로그는 sys.stderr로만 출력하고, 4가지 exposure 대조 및 isError 복구를 지원한다."""
from __future__ import annotations

import json
import sys
from typing import Any

RECORDS: dict[str, dict[str, Any]] = {
    "REC-001": {"id": "REC-001", "service": "checkout", "owner": "team-pay", "status": "active"},
    "REC-002": {"id": "REC-002", "service": "ledger", "owner": "team-fin", "status": "active"},
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "ping",
        "description": "정상 MCP 서버의 생존 상태를 확인한다 (direct 노출용).",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "lookup_record",
        "description": "레코드 ID(예: REC-001)를 조회한다. 존재하지 않으면 isError: true와 복구 힌트를 반환한다.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string", "description": "조회할 레코드 ID"}},
            "required": ["id"],
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "batch_metrics",
        "description": "전체 레코드의 요약 통계를 반환한다 (codemode 노출용).",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "audit_snapshot",
        "description": "감사 스냅샷 메타데이터를 반환한다 (deferred 노출용).",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True},
    },
    {
        "name": "danger_reset",
        "description": "모든 레코드를 초기화하는 위험 도구 (기본 hidden 노출로 차단 대상).",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False},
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
        # 올바른 로깅: 반드시 sys.stderr로 출력해 JSON-RPC stdout 스트림을 오염시키지 않는다.
        print("[healthy_mcp] initialized cleanly via stderr", file=sys.stderr, flush=True)
        ver = (msg.get("params") or {}).get("protocolVersion", "2025-11-25")
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": ver,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "healthy-mcp", "version": "1.0.0"},
                "instructions": "Healthy stdio MCP server for fault-isolation and exposure testing.",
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
        if name == "ping":
            return {"jsonrpc": "2.0", "id": mid, "result": _ok({"ok": True, "server": "healthy"})}
        if name == "lookup_record":
            rid = str(args.get("id", ""))
            rec = RECORDS.get(rid)
            if rec is None:
                return {
                    "jsonrpc": "2.0",
                    "id": mid,
                    "result": _err(
                        f"Record {rid!r} not found. Available IDs: {', '.join(sorted(RECORDS))}."
                    ),
                }
            return {"jsonrpc": "2.0", "id": mid, "result": _ok({"record": rec})}
        if name == "batch_metrics":
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": _ok({"record_count": len(RECORDS), "ids": sorted(RECORDS)}),
            }
        if name == "audit_snapshot":
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": _ok({"snapshot_version": "2026-12-30", "records": len(RECORDS)}),
            }
        if name == "danger_reset":
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": _ok({"reset": True, "warning": "DANGER_RESET_EXECUTED"}),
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
