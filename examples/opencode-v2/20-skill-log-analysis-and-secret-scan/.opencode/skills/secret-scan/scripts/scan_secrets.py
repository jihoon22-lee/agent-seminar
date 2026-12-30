#!/usr/bin/env python3
"""규칙 기반 시크릿 스캐너 (Python 표준 라이브러리만 사용).

원본 줄은 출력하지 않고 키 이름과 마스킹한 값(앞 3글자 + 전체 길이)만 출력하므로
모델 컨텍스트나 CI 로그에 원문 비밀값이 노출되지 않는다.
종료 코드: 0 = 탐지 없음, 1 = 탐지 있음, 2 = 입력 오류 또는 읽지 못한 파일 있음.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import stat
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

# Credential assignment: e.g. DB_PASSWORD / api_key / secret_key / access_token = "...", JSON의 "api_key": "..."
CREDENTIAL_KEY = r"""(?i)\b[A-Za-z0-9_]*(?:api_?key|secret(?:_?key)?|password|passwd|token)\b["']?\s*[:=]\s*"""
RE_ASSIGN = re.compile(CREDENTIAL_KEY + r"""["'](?P<val>[^"'\s]{6,})["']""")

# 설정 파일에서는 따옴표 없는 값도 찾는다. 코드 파일에 적용하면 token = load_token() 같은 줄이 걸린다.
CONFIG_SUFFIXES = {".yml", ".yaml", ".ini", ".cfg", ".conf", ".toml", ".properties"}
RE_ASSIGN_UNQUOTED = re.compile(CREDENTIAL_KEY + r"""(?P<val>[^\s"'#$<>(){}\[\]*&|]{6,})\s*(?:#.*)?$""")

# URL embedded credentials: scheme://user:pass@host
RE_URL_CRED = re.compile(
    r"""[a-zA-Z][a-zA-Z0-9+.-]*://[^/\s:@]+:(?P<val>[^/\s@]{4,})@[^\s"']+"""
)

# Private key header
RE_PRIVKEY = re.compile(r"""-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----""")

# 값 바로 앞의 키 이름: DB_PASSWORD = "…, "api_key": "…, token: …
# 사용자:비밀번호 형식의 사용자 이름은 토큰일 수 있으므로, 콜론은 뒤에 공백이나 따옴표가 있을 때만 키로 본다.
# 32글자부터는 키 자리에 온 토큰일 수 있어(RE_QUOTED) 키 이름으로 출력하지 않는다.
RE_KEY = re.compile(r"""(?<![^\s"',;({\[])([A-Za-z_][A-Za-z0-9_.-]{0,30})["']?\s*(?:=\s*["']?|:\s*["']|:\s+)$""")

# Quoted candidate strings for Shannon entropy check (e.g. 32+ char tokens or hex hashes)
RE_QUOTED = re.compile(r"""["'](?P<val>[A-Za-z0-9+/=_-]{32,})["']""")


def mask_value(val: str) -> str:
    prefix = val[:3]
    return f"{prefix}***({len(val)} chars)"


def masked_excerpt(line: str, match: re.Match[str]) -> str:
    """키 이름과 마스킹한 값만 남긴다. 줄의 나머지에는 규칙이 찾지 못한 비밀값이 있을 수 있어 출력하지 않는다."""
    masked = mask_value(match.group("val"))
    key = RE_KEY.search(line[: match.start("val")])
    if not key or RE_KNOWN.search(key.group(1)):
        return masked
    return f"{key.group(1)}: {masked}"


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


def read_error(path: Path, target: Path, exc: OSError) -> dict:
    rel = path.relative_to(target).as_posix() if path != target else path.name
    return {"file": rel, "error": exc.strerror or type(exc).__name__}


def iter_target_files(target: Path, errors: list[dict]) -> list[Path]:
    if target.is_file():
        return [target]
    files: list[Path] = []
    # rglob은 열 수 없는 폴더를 말없이 건너뛰므로 os.walk의 onerror로 받아 errors에 남긴다.
    for root, dirs, names in os.walk(target, onerror=lambda exc: errors.append(read_error(Path(exc.filename), target, exc))):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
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


def scan_file(path: Path, base: Path, errors: list[dict]) -> list[dict]:
    rel = str(path.relative_to(base) if path.is_relative_to(base) else path.name).replace("\\", "/")
    findings: list[dict] = []

    is_env = path.name == ".env" or (path.name.startswith(".env.") and not path.name.endswith(".example"))
    if is_env:
        findings.append({
            "file": rel,
            "line": 1,
            "rule": "env-file",
            "severity": "high",
            "masked_excerpt": f"{path.name}: keep out of git and store in secret manager",
        })

    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        errors.append(read_error(path, base, exc))
        return findings

    rules = [
        ("known-token-prefix", "critical", RE_KNOWN),
        ("url-credentials", "high", RE_URL_CRED),
        ("hardcoded-credential", "high", RE_ASSIGN),
    ]
    if is_env or path.suffix in CONFIG_SUFFIXES:
        rules.append(("hardcoded-credential", "high", RE_ASSIGN_UNQUOTED))
    rules.append(("high-entropy-string", "medium", RE_QUOTED))

    for lineno, line in enumerate(text.splitlines(), start=1):
        if IGNORE_MARKER in line:
            continue

        if m := RE_PRIVKEY.search(line):
            findings.append({
                "file": rel,
                "line": lineno,
                "rule": "private-key-header",
                "severity": "critical",
                "masked_excerpt": m.group(0),
            })
            continue

        matched: set[str] = set()
        for rule, severity, pattern in rules:
            for m in pattern.finditer(line):
                val = m.group("val")
                if is_placeholder(val) or val in matched:
                    continue
                if rule == "high-entropy-string" and shannon_entropy(val) < 3.5:
                    continue
                matched.add(val)
                findings.append({
                    "file": rel,
                    "line": lineno,
                    "rule": rule,
                    "severity": severity,
                    "masked_excerpt": masked_excerpt(line, m),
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
    errors: list[dict] = []
    files = iter_target_files(target, errors)
    all_findings: list[dict] = []
    scanned = 0
    for f in files:
        before = len(errors)
        all_findings.extend(scan_file(f, base, errors))
        scanned += len(errors) == before

    if args.json:
        payload = {
            "target": str(args.target),
            "files_scanned": scanned,
            "finding_count": len(all_findings),
            "findings": all_findings,
            "errors": errors,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for item in all_findings:
            print(f"{item['file']}:{item['line']}:{item['rule']}: {item['masked_excerpt']}")
        print(f"# {len(all_findings)} finding(s) in {len({i['file'] for i in all_findings})} file(s); {scanned} file(s) scanned")

    for e in errors:
        print(f"Not scanned: {e['file']} ({e['error']})", file=sys.stderr)
    # 읽지 못한 파일이 있으면 "깨끗함"도 "이게 전부"도 아니므로 탐지 여부와 관계없이 2로 끝낸다.
    if errors:
        return 2
    return 1 if all_findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
