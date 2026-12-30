#!/usr/bin/env python3
"""읽기 전용 SQLite 장애 티켓 stdio MCP 서버 (Pi 1.11.0 QuickJS codemode용).

보안 방어 설계:
- `?mode=ro` URI + `PRAGMA query_only = ON` 이중 읽기 전용 잠금 (DELETE/INSERT/DROP 차단)
- 모든 필터는 `?` 파라미터 바인딩, `group_by`는 허용 목록 화이트리스트만 허용
- 결과 건수 상한(MAX_LIMIT=20) + truncation 메타데이터
- `content` 텍스트 JSON과 `structuredContent`를 함께 반환해 QuickJS codemode에서 즉시 활용 가능
- 모든 도구에 MCP `annotations: { readOnlyHint: true, destructiveHint: false }` 선언
"""
from __future__ import annotations

import contextlib
import json
import os
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ALLOWED_SERVICES = ("payment", "auth", "gateway", "billing")
ALLOWED_SEVERITIES = ("SEV1", "SEV2", "SEV3", "SEV4")
ALLOWED_STATUSES = ("open", "investigating", "resolved", "closed")
ALLOWED_GROUP_BY = ("service", "severity", "status", "assignee")
MAX_LIMIT = 20


def resolve_db_path() -> Path:
    env_path = os.environ.get("TICKETS_DB")
    return Path(env_path).resolve() if env_path else (HERE / "tickets.db")


def open_readonly(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or resolve_db_path()
    if not path.is_file():
        raise FileNotFoundError(f"tickets DB not found: {path} (run seed_db.py first)")
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    return conn


def tool_ok(payload: dict) -> dict:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "structuredContent": payload,
        "isError": False,
    }


def tool_err(message: str) -> dict:
    return {
        "content": [{"type": "text", "text": message}],
        "isError": True,
    }


def search_tickets(args: dict) -> dict:
    service = args.get("service")
    severity = args.get("severity")
    status = args.get("status")
    query = args.get("query")
    raw_limit = args.get("limit", 10)
    try:
        limit = max(1, min(int(raw_limit), MAX_LIMIT))
    except (TypeError, ValueError):
        limit = 10

    if service is not None and service not in ALLOWED_SERVICES:
        return tool_err(f"'service' 값이 올바르지 않습니다: {service!r}. 허용 값: {', '.join(ALLOWED_SERVICES)}")
    if severity is not None and severity not in ALLOWED_SEVERITIES:
        return tool_err(f"'severity' 값이 올바르지 않습니다: {severity!r}. 허용 값: {', '.join(ALLOWED_SEVERITIES)}")
    if status is not None and status not in ALLOWED_STATUSES:
        return tool_err(f"'status' 값이 올바르지 않습니다: {status!r}. 허용 값: {', '.join(ALLOWED_STATUSES)}")

    clauses: list[str] = []
    params: list[object] = []
    if service:
        clauses.append("service = ?")
        params.append(service)
    if severity:
        clauses.append("severity = ?")
        params.append(severity)
    if status:
        clauses.append("status = ?")
        params.append(status)
    if query:
        escaped = str(query).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        clauses.append("title LIKE ? ESCAPE '\\'")
        params.append(f"%{escaped}%")

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    try:
        with contextlib.closing(open_readonly()) as conn:
            total = conn.execute(f"SELECT COUNT(*) FROM tickets{where}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT id, created_at, service, severity, status, assignee, file_hint, title "
                f"FROM tickets{where} ORDER BY created_at DESC LIMIT ?",
                [*params, limit],
            ).fetchall()
    except FileNotFoundError as exc:
        return tool_err(str(exc))

    items = [dict(r) for r in rows]
    return tool_ok({
        "total": total,
        "shown": len(items),
        "truncated": total > len(items),
        "tickets": items,
    })


def get_ticket(args: dict) -> dict:
    tid = args.get("id")
    try:
        tid_int = int(tid)
    except (TypeError, ValueError):
        return tool_err("'id'는 정수 티켓 번호여야 합니다.")
    try:
        with contextlib.closing(open_readonly()) as conn:
            row = conn.execute("SELECT * FROM tickets WHERE id = ?", (tid_int,)).fetchone()
    except FileNotFoundError as exc:
        return tool_err(str(exc))
    if row is None:
        return tool_err(f"티켓 #{tid_int}을 찾지 못했습니다. search_tickets로 번호를 먼저 확인하세요.")
    return tool_ok({"ticket": dict(row)})


def ticket_stats(args: dict) -> dict:
    group_by = args.get("group_by", "severity")
    if group_by not in ALLOWED_GROUP_BY:
        return tool_err(f"'group_by' 값이 올바르지 않습니다: {group_by!r}. 허용 값: {', '.join(ALLOWED_GROUP_BY)}")
    status = args.get("status")
    if status is not None and status not in ALLOWED_STATUSES:
        return tool_err(f"'status' 값이 올바르지 않습니다: {status!r}. 허용 값: {', '.join(ALLOWED_STATUSES)}")

    clauses = []
    params: list[object] = []
    if status:
        clauses.append("status = ?")
        params.append(status)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    try:
        with contextlib.closing(open_readonly()) as conn:
            rows = conn.execute(
                f"SELECT {group_by} AS k, COUNT(*) AS cnt FROM tickets{where} GROUP BY {group_by} ORDER BY cnt DESC, k ASC",
                params,
            ).fetchall()
    except FileNotFoundError as exc:
        return tool_err(str(exc))
    counts = {r["k"]: r["cnt"] for r in rows}
    return tool_ok({"group_by": group_by, "total": sum(counts.values()), "counts": counts})


READ_ONLY_HINTS = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True}

TOOLS = [
    {
        "name": "search_tickets",
        "description": "읽기 전용 장애 티켓 DB를 조건별(service, severity, status, query)로 검색해 JSON으로 반환한다. 최대 20건.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service": {"type": "string", "enum": list(ALLOWED_SERVICES)},
                "severity": {"type": "string", "enum": list(ALLOWED_SEVERITIES)},
                "status": {"type": "string", "enum": list(ALLOWED_STATUSES)},
                "query": {"type": "string", "description": "제목 부분 검색어"},
                "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIMIT},
            },
        },
        "annotations": READ_ONLY_HINTS,
    },
    {
        "name": "get_ticket",
        "description": "티켓 번호(id)로 장애 티켓 상세(file_hint, resolution 포함)를 조회한다.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "integer"}},
            "required": ["id"],
        },
        "annotations": READ_ONLY_HINTS,
    },
    {
        "name": "ticket_stats",
        "description": "티켓 건수를 service/severity/status/assignee 기준으로 집계한다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "group_by": {"type": "string", "enum": list(ALLOWED_GROUP_BY)},
                "status": {"type": "string", "enum": list(ALLOWED_STATUSES)},
            },
            "required": ["group_by"],
        },
        "annotations": READ_ONLY_HINTS,
    },
]


def handle(msg: dict) -> dict | None:
    mid = msg.get("id")
    method = msg.get("method")
    if method == "initialize":
        ver = msg.get("params", {}).get("protocolVersion", "2025-11-25")
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": ver,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "tickets-sqlite-pi", "version": "1.0.0"},
                "instructions": "Read-only incident ticket SQLite query server.",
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
        dispatch = {
            "search_tickets": search_tickets,
            "get_ticket": get_ticket,
            "ticket_stats": ticket_stats,
        }
        fn = dispatch.get(name)
        if fn is None:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool: {name}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": fn(args)}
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
