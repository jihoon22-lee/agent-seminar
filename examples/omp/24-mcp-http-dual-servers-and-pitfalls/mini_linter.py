"""단순 결정적 정적 분석 CLI (lint_cli_mcp.py가 shell=False로 안전 래핑하는 대상 바이너리 역할)."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

LINT_RULES: list[tuple[str, re.Pattern[str], str]] = [
    ("NO-TIMEOUT", re.compile(r"\brequests\.(?:get|post)\([^)]*\)(?!.*timeout)"), "외부 HTTP 호출에 timeout 미지정"),
    ("BARE-EXCEPT", re.compile(r"^\s*except\s*:\s*$"), "예외 타입 없는 bare except 사용"),
    ("SELECT-STAR", re.compile(r"SELECT\s+\*\s+FROM", re.I), "SELECT * 풀스캔 쿼리 사용"),
    ("TODO-FIXME", re.compile(r"#\s*(?:TODO|FIXME)\b"), "미해결 TODO/FIXME 주석 잔존"),
]


def scan_file(path: Path) -> dict:
    findings: list[dict] = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
        for rule_id, regex, desc in LINT_RULES:
            if regex.search(line):
                if rule_id == "NO-TIMEOUT" and "timeout=" in line:
                    continue
                findings.append({"line": lineno, "rule": rule_id, "message": desc})
    return {"file": path.name, "finding_count": len(findings), "findings": findings}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Deterministic mini static analyzer")
    ap.add_argument("target", type=Path)
    args = ap.parse_args(argv)
    if not args.target.is_file():
        print(json.dumps({"error": f"File not found: {args.target}"}), file=sys.stderr)
        return 2
    print(json.dumps(scan_file(args.target), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
