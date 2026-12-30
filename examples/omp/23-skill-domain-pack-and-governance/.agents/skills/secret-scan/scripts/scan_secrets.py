"""결정적 마스킹 시크릿 스캐너 (Python 표준 라이브러리 전용, exit 0=깨끗 / 1=탐지 / 2=오류)."""
from __future__ import annotations

import argparse
import json
import os
import re
import stat
import sys
from pathlib import Path

IGNORE_MARKER = "secret-scan: ignore"
SAFE_PLACEHOLDERS = {"changeme", "placeholder", "example", "your_password_here", "redacted", "<secret>"}

# 규칙은 런타임에 조립해 저장소 자체의 벤더 시크릿 오탐을 방지한다.
VENDOR_PREFIXES = (
    "gh" + "p_[A-Za-z0-9]{20,}",
    "AK" + "IA[0-9A-Z]{16}",
    "sk-" + "[A-Za-z0-9_-]{20,}",
    r"FAKE_TOK_[A-Za-z0-9_]{8,}",
    r"DEMO_KEY_[A-Za-z0-9_]{8,}",
)

CREDENTIAL_KEY = r"""\b[A-Za-z0-9_]*(?:password|passwd|api_?key|secret|token)\b["']?\s*[:=]\s*"""

RULES: list[tuple[str, re.Pattern[str]]] = [
    ("known-token-prefix", re.compile("(" + "|".join(VENDOR_PREFIXES) + ")")),
    # KEY = "value" 와 JSON의 "key": "value"
    ("hardcoded-credential", re.compile("(?i)" + CREDENTIAL_KEY + r"""["']([^"'\s]{6,})["']""")),
    (
        "url-credentials",
        re.compile(r"""(?i)\b(?:postgres(?:ql)?|mysql|redis|amqp|mongodb)://[^/\s:@]+:([^/\s@]+)@"""),
    ),
    (
        "private-key-header",
        re.compile(r"(-----BEGIN [A-Z ]*PRIVATE KEY-----)"),
    ),
]


# 설정 파일에서는 따옴표 없는 값도 찾는다. 코드 파일에 적용하면 token = load_token() 같은 줄이 걸린다.
CONFIG_SUFFIXES = {".yml", ".yaml", ".ini", ".cfg", ".conf", ".toml", ".properties"}
UNQUOTED_CREDENTIAL = (
    "hardcoded-credential",
    re.compile(r"(?i)^\s*(?:export\s+|-\s+)?" + CREDENTIAL_KEY + r"""([^\s"'#$<>(){}\[\]*&|]{6,})\s*(?:#.*)?$"""),
)


def mask_value(raw: str) -> str:
    prefix = raw[:3] if len(raw) >= 3 else raw[:1]
    return f"{prefix}***({len(raw)} chars)"


def read_error(path: Path, target: Path, exc: OSError) -> dict:
    rel = path.relative_to(target).as_posix() if path != target else path.name
    return {"file": rel, "error": exc.strerror or type(exc).__name__}


def iter_files(target: Path, errors: list[dict]) -> list[Path]:
    if target.is_file():
        return [target]
    files: list[Path] = []
    # rglob은 열 수 없는 폴더를 말없이 건너뛰므로 os.walk의 onerror로 받아 errors에 남긴다.
    for root, dirs, names in os.walk(target, onerror=lambda exc: errors.append(read_error(Path(exc.filename), target, exc))):
        dirs[:] = [d for d in dirs if d not in {".git", "__pycache__", "node_modules"}]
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


def scan_path(target: Path) -> dict:
    findings: list[dict] = []
    errors: list[dict] = []
    files = iter_files(target, errors)
    scanned = 0
    for fp in files:
        rel = fp.name if target.is_file() else fp.relative_to(target).as_posix()
        is_env = fp.name == ".env" or fp.name.startswith(".env.")
        rules = [*RULES, UNQUOTED_CREDENTIAL] if is_env or fp.suffix in CONFIG_SUFFIXES else RULES
        if is_env:
            findings.append({"file": rel, "line": 0, "rule": "env-file", "masked": ".en***(env)"})
        try:
            text = fp.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            errors.append(read_error(fp, target, exc))
            continue
        scanned += 1
        for lineno, line in enumerate(text.splitlines(), start=1):
            if IGNORE_MARKER in line:
                continue
            matched_values: set[str] = set()
            for rule_name, regex in rules:
                for m in regex.finditer(line):
                    val = m.group(1) if m.lastindex else m.group(0)
                    if val.lower() in SAFE_PLACEHOLDERS:
                        continue
                    if val in matched_values:
                        continue
                    matched_values.add(val)
                    findings.append(
                        {
                            "file": rel,
                            "line": lineno,
                            "rule": rule_name,
                            "masked": mask_value(val),
                        }
                    )
    return {
        "target": str(target),
        "scanned_files": scanned,
        "finding_count": len(findings),
        "findings": findings,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Deterministic masked secret scanner (exit 0/1/2)")
    ap.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON report")
    ap.add_argument("target", type=Path)
    args = ap.parse_args(argv)

    if not args.target.exists():
        err = {"error": f"Target path does not exist: {args.target}"}
        print(json.dumps(err, ensure_ascii=False), file=sys.stderr)
        return 2

    report = scan_path(args.target)
    if args.as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Scanned {report['scanned_files']} file(s), {report['finding_count']} finding(s).")
        for f in report["findings"]:
            print(f"  {f['file']}:{f['line']} [{f['rule']}] {f['masked']}")
    for e in report["errors"]:
        print(f"Not scanned: {e['file']} ({e['error']})", file=sys.stderr)
    # 읽지 못한 파일이 있으면 "깨끗함"도 "이게 전부"도 아니므로 탐지 여부와 관계없이 2로 끝낸다.
    if report["errors"]:
        return 2
    return 1 if report["finding_count"] > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
