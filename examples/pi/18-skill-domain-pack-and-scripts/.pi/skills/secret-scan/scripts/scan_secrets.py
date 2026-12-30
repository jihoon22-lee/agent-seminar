#!/usr/bin/env python3
"""결정적 시크릿 스캐너 (표준 라이브러리 전용) — 마스킹 출력 + 종료 코드 0/1/2 계약."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

PLACEHOLDERS = {"changeme", "replace-me", "your-api-key", "example", "todo", "xxx", "placeholder"}

RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "known-token-prefix",
        re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{20,}|FAKE_TOK_[A-Za-z0-9_]{12,}|DEMO_KEY_[A-Za-z0-9_]{12,})\b"),
    ),
    (
        "url-credentials",
        re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+:([^/\s@]{6,})@[^\s\"']+"),
    ),
    (
        "hardcoded-credential",
        re.compile(r"(?i)\b[A-Z0-9_]*(?:password|passwd|secret|api_key|apikey|token)\b\s*[:=]\s*[\"']([^\"'\s]{8,})[\"']"),
    ),
    (
        "private-key-header",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DEMO )?PRIVATE KEY-----"),
    ),
]


def mask_value(val: str) -> str:
    prefix = val[:3] if len(val) >= 3 else val
    return f"{prefix}***({len(val)} chars)"


def iter_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    files: list[Path] = []
    for p in sorted(target.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            files.append(p)
    return files


def scan_target(target: Path) -> list[dict]:
    findings: list[dict] = []
    for fpath in iter_files(target):
        if fpath.name == ".env" or (fpath.name.startswith(".env.") and not fpath.name.endswith(".example")):
            findings.append(
                {
                    "file": str(fpath),
                    "line": 0,
                    "rule": "env-file",
                    "masked": mask_value(fpath.name),
                }
            )
        text = fpath.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            if "secret-scan: ignore" in line:
                continue
            for rule_name, pattern in RULES:
                for match in pattern.finditer(line):
                    raw_secret = match.group(1) if match.lastindex else match.group(0)
                    if raw_secret.lower() in PLACEHOLDERS:
                        continue
                    findings.append(
                        {
                            "file": str(fpath),
                            "line": lineno,
                            "rule": rule_name,
                            "masked": mask_value(raw_secret),
                        }
                    )
    return findings


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic masked secret scanner")
    ap.add_argument("target", type=Path)
    ap.add_argument("--json", dest="as_json", action="store_true")
    args = ap.parse_args()

    if not args.target.exists():
        err = {"error": f"target not found: {args.target}"}
        print(json.dumps(err, ensure_ascii=False), file=sys.stderr)
        return 2

    findings = scan_target(args.target)
    report = {
        "target": str(args.target),
        "finding_count": len(findings),
        "findings": findings,
    }
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Scanned {args.target}: {len(findings)} finding(s)")
        for f in findings:
            print(f"  - [{f['rule']}] {f['file']}:{f['line']} -> {f['masked']}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
