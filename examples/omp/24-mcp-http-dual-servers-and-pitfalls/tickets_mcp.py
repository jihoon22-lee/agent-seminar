"""읽기 전용 SQLite stdio MCP 서버 (?mode=ro + PRAGMA query_only=ON, Python 표준 라이브러리 전용)."""
from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

ALLOWED_SERVICES = {"payment", "billing", "gateway"}
ALLOWED_STATUSES = {"open", "closed", "resolved"}


def open_readonly(db_path: Path) -> sqlite3.Connection:
    resolved = Path(db_path).resolve()
    conn = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    return conn


def _db_path() -> Path:
    raw = os.environ.get("TICKETS_DB", "")
    if not raw:
        raise RuntimeError("TICKETS_DB environment variable is not set")
    return Path(raw)


def _ok(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
        "structuredContent": data,
        "isError": False,
    }


def _err(message: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": message}], "isError": True}


def handle_tool_call(name: str, args: dict[str, Any]) -> dict[str, Any]:
    try:
        conn = open_readonly(_db_path())
    except Exception as exc:  # noqa: BLE001
        return _err(f"DB 열기 실패(읽기 전용): {exc}")

    try:
        if name == "search_tickets":
            clauses: list[str] = []
            params: list[Any] = []
            status = args.get("status")
            service = args.get("service")
            limit = int(args.get("limit", 10))
            if status:
                if status not in ALLOWED_STATUSES:
                    return _err(f"허용되지 않은 status '{status}'. 가능 값: {sorted(ALLOWED_STATUSES)}")
                clauses.append("status = ?")
                params.append(status)
            if service:
                if service not in ALLOWED_SERVICES:
                    return _err(f"허용되지 않은 service '{service}'. 가능 값: {sorted(ALLOWED_SERVICES)}")
                clauses.append("service = ?")
                params.append(service)
            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            rows = conn.execute(
                f"SELECT id, service, severity, status, title, file_hint FROM tickets {where} ORDER BY id LIMIT ?",
                (*params, max(1, min(limit, 50))),
            ).fetchall()
            tickets = [dict(r) for r in rows]
            return _ok({"total": len(tickets), "tickets": tickets})

        if name == "get_ticket":
            tid = int(args.get("id", -1))
            row = conn.execute(
                "SELECT id, service, severity, status, title, file_hint FROM tickets WHERE id = ?",
                (tid,),
            ).fetchone()
            if row is None:
                ids = [r[0] for r in conn.execute("SELECT id FROM tickets ORDER BY id").fetchall()]
                return _err(f"티켓 #{tid}를 찾을 수 없습니다. 조회 가능한 ID 목록: {ids}")
            return _ok({"ticket": dict(row)})

        if name == "ticket_stats":
            group_by = args.get("group_by", "severity")
            if group_by not in {"severity", "service", "status"}:
                return _err("group_by는 severity, service, status 중 하나여야 합니다.")
            rows = conn.execute(f"SELECT {group_by} AS k, COUNT(*) AS c FROM tickets GROUP BY {group_by}").fetchall()
            return _ok({"group_by": group_by, "counts": {r["k"]: r["c"] for r in rows}})

        return _err(f"알 수 없는 도구: {name}")
    finally:
        conn.close()


TOOLS = [
    {
        "name": "search_tickets",
        "description": "상태·서비스별로 장애 티켓을 읽기 전용 조회합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": sorted(ALLOWED_STATUSES)},
                "service": {"type": "string", "enum": sorted(ALLOWED_SERVICES)},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
        },
    },
    {
        "name": "get_ticket",
        "description": "특정 티켓 ID의 상세 정보를 조회합니다. 없는 ID는 복구 힌트와 함께 isError:true를 반환합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "integer"}},
            "required": ["id"],
        },
    },
    {
        "name": "ticket_stats",
        "description": "심각도(severity)·서비스(service)·상태(status)별 티켓 건수를 집계합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {"group_by": {"type": "string", "enum": ["severity", "service", "status"]}},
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
        if method == "notifications/initialized" or mid is None:
            continue
        if method == "initialize":
            res: dict[str, Any] = {
                "protocolVersion": msg.get("params", {}).get("protocolVersion", "2025-11-25"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "tickets", "version": "1.0.0"},
            }
        elif method == "tools/list":
            res = {"tools": TOOLS}
        elif method == "tools/call":
            params = msg.get("params") or {}
            res = handle_tool_call(params.get("name", ""), params.get("arguments") or {})
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
