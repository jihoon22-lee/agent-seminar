"""릴리스 티켓 상태 검증 및 배포 노트 생성 스크립트 (Skill 방식)."""
from __future__ import annotations

import argparse
import json
import pathlib
import sys


def validate_release(data: dict, release: str) -> dict:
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


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="릴리스 티켓 상태 검증 및 배포 노트 생성")
    parser.add_argument("--release", required=True, help="검증할 릴리스 버전 (예: v2.8.0)")
    args = parser.parse_args()

    data_path = pathlib.Path(__file__).resolve().parent.parent / "tickets.json"
    data = json.loads(data_path.read_text(encoding="utf-8"))
    result = validate_release(data, args.release)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
