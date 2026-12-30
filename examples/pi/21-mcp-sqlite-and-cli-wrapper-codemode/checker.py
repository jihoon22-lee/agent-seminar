#!/usr/bin/env python3
"""독립 정적 분석 CLI 스크립트 (lint_cli_mcp.py가 래핑하는 사내 CLI 도구 모사)."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

RULES = [
    ("NO-TIMEOUT", "high", "외부 HTTP 호출에 timeout= 인자가 누락되어 워커가 무한 대기할 수 있습니다."),
    ("BARE-EXCEPT", "high", "광범위한 bare except: 는 장애 원인과 스택트레이스를 삼킵니다."),
    ("SELECT-STAR", "medium", "LIMIT 없는 SELECT * 쿼리는 대용량 테이블 풀스캔과 메모리 급증을 유발합니다."),
    ("TODO-FIXME", "low", "운영 코드에 미해결 TODO/FIXME 마커가 남아 있습니다."),
]

RE_HTTP = re.compile(r"\b(?:requests\.(?:get|post|put|delete)|urlopen)\s*\(")
RE_BARE_EXCEPT = re.compile(r"^\s*except\s*:\s*(?:#.*)?$")
RE_SELECT_STAR = re.compile(r"(?i)SELECT\s+\*\s+FROM\b")
RE_TODO = re.compile(r"#\s*(?:TODO|FIXME)\b")


def check_file(path: Path) -> list[dict]:
    findings: list[dict] = []
    text = path.read_text(encoding="utf-8", errors="replace")
    for lineno, line in enumerate(text.splitlines(), start=1):
        if RE_HTTP.search(line) and "timeout=" not in line:
            findings.append({
                "line": lineno,
                "rule": "NO-TIMEOUT",
                "severity": "high",
                "message": "HTTP call without timeout=",
            })
        if RE_BARE_EXCEPT.match(line):
            findings.append({
                "line": lineno,
                "rule": "BARE-EXCEPT",
                "severity": "high",
                "message": "bare except swallows exceptions",
            })
        if RE_SELECT_STAR.search(line) and "LIMIT" not in line.upper():
            findings.append({
                "line": lineno,
                "rule": "SELECT-STAR",
                "severity": "medium",
                "message": "SELECT * without LIMIT clause",
            })
        if RE_TODO.search(line):
            findings.append({
                "line": lineno,
                "rule": "TODO-FIXME",
                "severity": "low",
                "message": "unresolved TODO/FIXME comment",
            })
    return findings


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Deterministic service code linter CLI")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output")
    parser.add_argument("--list-rules", action="store_true", help="List supported rules")
    parser.add_argument("file", nargs="?", help="File path to check")
    args = parser.parse_args()

    if args.list_rules:
        out = [{"rule": r, "severity": s, "description": d} for r, s, d in RULES]
        print(json.dumps({"rules": out}, ensure_ascii=False))
        return 0

    if not args.file:
        print("error: file argument required", file=sys.stderr)
        return 2

    target = Path(args.file)
    if not target.is_file():
        print(f"error: file not found: {args.file}", file=sys.stderr)
        return 2

    findings = check_file(target)
    payload = {
        "file": args.file.replace("\\", "/"),
        "finding_count": len(findings),
        "findings": findings,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        for f in findings:
            print(f"{payload['file']}:{f['line']}: [{f['severity']}] {f['rule']} - {f['message']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
