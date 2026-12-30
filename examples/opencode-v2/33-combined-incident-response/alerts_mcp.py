"""SQLite 장애 경보·배포 이력 조회 MCP 서버 (읽기 전용 mode=ro)."""
from __future__ import annotations

import json
import pathlib
import sqlite3
import sys

DB_PATH = pathlib.Path(__file__).resolve().parent / "incidents.db"

TOOLS = [
    {
        "name": "list_alerts",
        "description": "SQLite 경보 테이블에서 서비스/상태별 장애 경보를 조회한다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service": {"type": "string", "description": "서비스 이름 (예: payment, auth)"},
                "status": {"type": "string", "description": "경보 상태 (firing, resolved)"},
            },
        },
    },
    {
        "name": "recent_deploys",
        "description": "최근 배포 이력과 변경 내역을 서비스별로 조회한다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "service": {"type": "string", "description": "서비스 이름 (예: payment)"},
            },
        },
    },
]


def open_ro() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError("incidents.db 가 없습니다. 먼저 `python3 prepare.py` 를 실행하세요.")
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def handle_call(name: str, args: dict) -> dict:
    with open_ro() as conn:
        if name == "list_alerts":
            sql = "SELECT id, service, severity, status, fired_at, p99_ms, summary FROM alerts WHERE 1=1"
            params: list[str] = []
            if args.get("service"):
                sql += " AND service = ?"
                params.append(str(args["service"]))
            if args.get("status"):
                sql += " AND status = ?"
                params.append(str(args["status"]))
            sql += " ORDER BY fired_at DESC"
            rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
            return {"content": [{"type": "text", "text": json.dumps(rows, ensure_ascii=False)}], "isError": False}

        if name == "recent_deploys":
            sql = "SELECT id, service, version, deployed_at, author, change_note FROM deploys WHERE 1=1"
            params = []
            if args.get("service"):
                sql += " AND service = ?"
                params.append(str(args["service"]))
            sql += " ORDER BY deployed_at DESC"
            rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
            return {"content": [{"type": "text", "text": json.dumps(rows, ensure_ascii=False)}], "isError": False}

    return {"content": [{"type": "text", "text": f"unknown tool: {name}"}], "isError": True}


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
                "serverInfo": {"name": "alerts", "version": "1.0.0"},
            }
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {"tools": TOOLS}
        elif method == "tools/call":
            params = msg.get("params") or {}
            try:
                res = handle_call(str(params.get("name", "")), params.get("arguments") or {})
            except Exception as exc:  # noqa: BLE001
                res = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
