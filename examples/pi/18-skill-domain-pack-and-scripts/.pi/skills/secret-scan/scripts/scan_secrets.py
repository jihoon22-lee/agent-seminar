#!/usr/bin/env python3
"""결정적 시크릿 스캐너 (표준 라이브러리 전용) — 마스킹 출력 + 종료 코드 0/1/2 계약."""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from pathlib import Path

PLACEHOLDERS = {"changeme", "replace-me", "your-api-key", "example", "todo", "xxx", "placeholder"}

# KEY = "value", key: value 뿐 아니라 JSON의 "key": "value" 처럼 키를 따옴표로 감싼 표기도 받는다.
CREDENTIAL_KEY = r"""(?i)\b[A-Z0-9_]*(?:password|passwd|secret|api_key|apikey|token)\b["']?\s*[:=]\s*"""

RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "known-token-prefix",
        re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9_-]{20,}|FAKE_TOK_[A-Za-z0-9_]{12,}|DEMO_KEY_[A-Za-z0-9_]{12,})\b"),
    ),
    (
        "url-credentials",
        re.compile(r"[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+:([^/\s@]{6,})@[^\s\"']+"),
    ),
    (
        "hardcoded-credential",
        re.compile(CREDENTIAL_KEY + r"""["']([^"'\s]{8,})["']"""),
    ),
    (
        "private-key-header",
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    ),
]

# 설정 파일에서는 따옴표 없는 값도 찾는다. 코드 파일에 적용하면 token = load_token() 같은 줄이 걸린다.
CONFIG_SUFFIXES = {".yml", ".yaml", ".ini", ".cfg", ".conf", ".toml", ".properties"}
UNQUOTED_CREDENTIAL = (
    "hardcoded-credential",
    re.compile(CREDENTIAL_KEY + r"""([^\s"'#$<>(){}\[\]*&|]{8,})\s*(?:#.*)?$"""),
)


def mask_value(val: str) -> str:
    prefix = val[:3] if len(val) >= 3 else val
    return f"{prefix}***({len(val)} chars)"


def read_error(path: Path, target: Path, exc: OSError) -> dict:
    rel = path.relative_to(target).as_posix() if path != target else path.name
    return {"file": rel, "error": exc.strerror or type(exc).__name__}


def iter_files(target: Path, errors: list[dict]) -> list[Path]:
    if target.is_file():
        return [target]
    files: list[Path] = []
    # rglob은 열 수 없는 폴더를 말없이 건너뛰므로 os.walk의 onerror로 받아 errors에 남긴다.
    for root, dirs, names in os.walk(target, onerror=lambda exc: errors.append(read_error(Path(exc.filename), target, exc))):
        dirs[:] = [d for d in dirs if d not in {"__pycache__"}]
        for name in names:
            p = Path(root, name)
            try:
                if stat.S_ISREG(p.stat().st_mode):
                    files.append(p)
            except FileNotFoundError:  # 끊어진 심볼릭 링크
                continue
            except OSError as exc:
                errors.append(read_error(p, target, exc))
    return sorted(files)


def scan_target(target: Path) -> tuple[list[dict], list[dict]]:
    findings: list[dict] = []
    errors: list[dict] = []
    for fpath in iter_files(target, errors):
        is_env = fpath.name == ".env" or (fpath.name.startswith(".env.") and not fpath.name.endswith(".example"))
        rules = [*RULES, UNQUOTED_CREDENTIAL] if is_env or fpath.suffix in CONFIG_SUFFIXES else RULES
        if is_env:
            findings.append(
                {
                    "file": str(fpath),
                    "line": 0,
                    "rule": "env-file",
                    "masked": mask_value(fpath.name),
                }
            )
        try:
            text = fpath.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            errors.append(read_error(fpath, target, exc))
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            if "secret-scan: ignore" in line:
                continue
            seen: set[str] = set()
            for rule_name, pattern in rules:
                for match in pattern.finditer(line):
                    raw_secret = match.group(1) if match.lastindex else match.group(0)
                    if raw_secret.lower() in PLACEHOLDERS or raw_secret in seen:
                        continue
                    seen.add(raw_secret)
                    findings.append(
                        {
                            "file": str(fpath),
                            "line": lineno,
                            "rule": rule_name,
                            "masked": mask_value(raw_secret),
                        }
                    )
    return findings, errors


def main() -> int:
    ap = argparse.ArgumentParser(description="Deterministic masked secret scanner")
    ap.add_argument("target", type=Path)
    ap.add_argument("--json", dest="as_json", action="store_true")
    args = ap.parse_args()

    if not args.target.exists():
        err = {"error": f"target not found: {args.target}"}
        print(json.dumps(err, ensure_ascii=False), file=sys.stderr)
        return 2

    findings, errors = scan_target(args.target)
    report = {
        "target": str(args.target),
        "finding_count": len(findings),
        "findings": findings,
        "errors": errors,
    }
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Scanned {args.target}: {len(findings)} finding(s)")
        for f in findings:
            print(f"  - [{f['rule']}] {f['file']}:{f['line']} -> {f['masked']}")
    for e in errors:
        print(f"Not scanned: {e['file']} ({e['error']})", file=sys.stderr)
    # 읽지 못한 파일이 있으면 "깨끗함"도 "이게 전부"도 아니므로 탐지 여부와 관계없이 2로 끝낸다.
    if errors:
        return 2
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
