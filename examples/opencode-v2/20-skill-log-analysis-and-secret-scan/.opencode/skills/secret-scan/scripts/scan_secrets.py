#!/usr/bin/env python3
"""규칙 기반 시크릿 스캐너 (Python 표준 라이브러리만 사용).

탐지된 시크릿 값은 항상 앞 3글자 + 전체 길이로 마스킹해 출력하므로
모델 컨텍스트나 CI 로그에 원문 비밀값이 노출되지 않는다.
종료 코드: 0 = 탐지 없음, 1 = 탐지 있음, 2 = 입력 오류.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

IGNORE_MARKER = "secret-scan: ignore"

PLACEHOLDERS = {
    "changeme",
    "replace-me",
    "replace_me",
    "your-api-key",
    "your_api_key",
    "example",
    "dummy",
    "test",
    "todo",
    "none",
    "null",
    "localhost",
}

SKIP_DIRS = {".git", ".opencode", "__pycache__", "node_modules", ".venv"}

# Well-known token prefixes (both real vendor prefixes and synthetic seminar demo prefixes)
RE_KNOWN = re.compile(
    r"""(?P<val>(?:ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9_-]{20,}|FAKE_TOK_[A-Za-z0-9_-]{12,}|DEMO_KEY_[A-Za-z0-9_-]{12,}))"""
)

# Credential assignment: e.g. DB_PASSWORD / api_key / secret_key / access_token = "..."
RE_ASSIGN = re.compile(
    r"""(?i)\b[A-Za-z0-9_]*(?:api_?key|secret(?:_?key)?|password|passwd|access_?token|auth_?token)\b\s*[:=]\s*["'](?P<val>[^"'\s]{6,})["']"""
)

# URL embedded credentials: scheme://user:pass@host
RE_URL_CRED = re.compile(
    r"""[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+:(?P<val>[^/\s@]{4,})@[^\s"']+"""
)

# Private key header
RE_PRIVKEY = re.compile(r"""-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----""")

# Quoted candidate strings for Shannon entropy check (e.g. 32+ char tokens or hex hashes)
RE_QUOTED = re.compile(r"""["'](?P<val>[A-Za-z0-9+/=_-]{32,})["']""")


def mask_value(val: str) -> str:
    prefix = val[:3]
    return f"{prefix}***({len(val)} chars)"


def is_placeholder(val: str) -> bool:
    low = val.strip().lower()
    if low in PLACEHOLDERS:
        return True
    if low.startswith("${") or low.startswith("<") or "os.environ" in low:
        return True
    return False


def shannon_entropy(s: str) -> float:
    if not s:
        return 0.0
    freq: dict[str, int] = {}
    for ch in s:
        freq[ch] = freq.get(ch, 0) + 1
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in freq.values())


def iter_target_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    files: list[Path] = []
    for p in sorted(target.rglob("*")):
        if not p.is_file():
            continue
        if any(part in SKIP_DIRS for part in p.parts):
            continue
        files.append(p)
    return files


def scan_file(path: Path, base: Path) -> list[dict]:
    rel = str(path.relative_to(base) if path.is_relative_to(base) else path.name).replace("\\", "/")
    findings: list[dict] = []

    if path.name == ".env" or (path.name.startswith(".env.") and not path.name.endswith(".example")):
        findings.append({
            "file": rel,
            "line": 1,
            "rule": "env-file",
            "severity": "high",
            "masked_excerpt": f"{path.name}: keep out of git and store in secret manager",
        })

    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return findings

    for lineno, line in enumerate(text.splitlines(), start=1):
        if IGNORE_MARKER in line:
            continue

        matched_vals: set[str] = set()

        if RE_PRIVKEY.search(line):
            findings.append({
                "file": rel,
                "line": lineno,
                "rule": "private-key-header",
                "severity": "critical",
                "masked_excerpt": RE_PRIVKEY.search(line).group(0),
            })
            continue

        for m in RE_KNOWN.finditer(line):
            val = m.group("val")
            if is_placeholder(val):
                continue
            matched_vals.add(val)
            findings.append({
                "file": rel,
                "line": lineno,
                "rule": "known-token-prefix",
                "severity": "critical",
                "masked_excerpt": line.replace(val, mask_value(val)).strip(),
            })

        for m in RE_URL_CRED.finditer(line):
            val = m.group("val")
            if is_placeholder(val) or val in matched_vals:
                continue
            matched_vals.add(val)
            findings.append({
                "file": rel,
                "line": lineno,
                "rule": "url-credentials",
                "severity": "high",
                "masked_excerpt": line.replace(val, mask_value(val)).strip(),
            })

        for m in RE_ASSIGN.finditer(line):
            val = m.group("val")
            if is_placeholder(val) or val in matched_vals:
                continue
            matched_vals.add(val)
            findings.append({
                "file": rel,
                "line": lineno,
                "rule": "hardcoded-credential",
                "severity": "high",
                "masked_excerpt": line.replace(val, mask_value(val)).strip(),
            })

        for m in RE_QUOTED.finditer(line):
            val = m.group("val")
            if is_placeholder(val) or val in matched_vals:
                continue
            if shannon_entropy(val) >= 3.5:
                matched_vals.add(val)
                findings.append({
                    "file": rel,
                    "line": lineno,
                    "rule": "high-entropy-string",
                    "severity": "medium",
                    "masked_excerpt": line.replace(val, mask_value(val)).strip(),
                })

    return findings


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Deterministic rule-based secret scanner")
    parser.add_argument("target", nargs="?", default=".", help="File or directory to scan")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output")
    args = parser.parse_args()

    target = Path(args.target).resolve()
    if not target.exists():
        print(json.dumps({"error": f"target not found: {args.target}"}), file=sys.stderr)
        return 2

    base = target.parent if target.is_file() else target
    files = iter_target_files(target)
    all_findings: list[dict] = []
    for f in files:
        all_findings.extend(scan_file(f, base))

    if args.json:
        payload = {
            "target": str(args.target),
            "files_scanned": len(files),
            "finding_count": len(all_findings),
            "findings": all_findings,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for item in all_findings:
            print(f"{item['file']}:{item['line']}:{item['rule']}: {item['masked_excerpt']}")
        print(f"# {len(all_findings)} finding(s) in {len({i['file'] for i in all_findings})} file(s); {len(files)} file(s) scanned")

    return 1 if all_findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
