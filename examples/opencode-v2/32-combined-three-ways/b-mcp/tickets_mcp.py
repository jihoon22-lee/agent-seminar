"""릴리스 티켓 검증 로컬 MCP 서버 (OpenCode v2 Code Mode execute 로 호출)."""
from __future__ import annotations

import json
import pathlib
import sys

DATA_PATH = pathlib.Path(__file__).resolve().parent / "tickets.json"


def load_data() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def validate_release(release: str) -> dict:
    data = load_data()
    rel = (data.get("releases") or {}).get(release)
    if not rel:
        return {
            "release": release,
            "found": False,
            "verdict": "NOT_FOUND",
            "total": 0,
            "blocker_count": 0,
            "blockers": [],
            "notes": f"# Release {release} — NOT_FOUND\n",
        }

    tickets = rel.get("tickets") or []
    blockers = []
    for t in tickets:
        reasons = []
        if t.get("status") != "done":
            reasons.append(f"status={t.get('status')}")
        if not t.get("qa_signed"):
            reasons.append("qa_signed=false")
        if reasons:
            blockers.append(
                {
                    "id": t["id"],
                    "priority": t["priority"],
                    "owner": t["owner"],
                    "reasons": reasons,
                }
            )

    verdict = "READY" if tickets and not blockers else "BLOCKED"
    lines = [
        f"# Release {release} — {verdict}",
        f"- Target date: {rel.get('target_date', 'TBD')}",
        f"- Total tickets: {len(tickets)} (Blockers: {len(blockers)})",
    ]
    if blockers:
        lines.append("## Blockers")
        for b in blockers:
            lines.append(f"- {b['id']} [{b['priority']}] {', '.join(b['reasons'])} ({b['owner']})")
    lines.append("## Changes")
    for t in tickets:
        lines.append(f"- [{t['kind']}] {t['id']}: {t['title']} ({t['owner']})")

    return {
        "release": release,
        "found": True,
        "verdict": verdict,
        "total": len(tickets),
        "blocker_count": len(blockers),
        "blockers": blockers,
        "notes": "\n".join(lines) + "\n",
    }


TOOLS = [
    {
        "name": "list_releases",
        "description": "등록된 릴리스 버전 목록과 목표 배포일을 반환한다.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "validate_release",
        "description": "지정한 릴리스의 티켓 완료 여부·QA 서명을 검증하고 배포 노트를 생성한다.",
        "inputSchema": {
            "type": "object",
            "properties": {"release": {"type": "string", "description": "릴리스 버전 (예: v2.8.0)"}},
            "required": ["release"],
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
                "serverInfo": {"name": "tickets", "version": "2.0.0"},
            }
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {"tools": TOOLS}
        elif method == "tools/call":
            params = msg.get("params") or {}
            name = params.get("name")
            args = params.get("arguments") or {}
            if name == "list_releases":
                rels = load_data().get("releases") or {}
                payload = [{"release": k, "target_date": v.get("target_date"), "tickets": len(v.get("tickets", []))} for k, v in rels.items()]
                res = {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "isError": False}
            elif name == "validate_release":
                payload = validate_release(str(args.get("release", "")))
                res = {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "isError": False}
            else:
                res = {"content": [{"type": "text", "text": f"unknown tool: {name}"}], "isError": True}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
