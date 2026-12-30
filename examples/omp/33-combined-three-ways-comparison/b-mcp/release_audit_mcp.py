"""Way 2 (stdio MCP): 5개 도구를 노출하는 릴리스 준비 상태 감사 MCP 서버."""
from __future__ import annotations

import json
import pathlib
import re
import sys
from typing import Any

SEMVER_GA_RE = re.compile(r"^\d+\.\d+\.\d+$")
SECRET_RE = re.compile(r"(?:sk-live-[A-Za-z0-9]{8,}|ghp_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16})")
FIXTURE_ROOT = pathlib.Path(__file__).resolve().parent.parent / "fixture"


def _audit(release: str) -> dict[str, Any]:
    rel_dir = FIXTURE_ROOT / release
    pkg = json.loads((rel_dir / "package.json").read_text(encoding="utf-8"))
    version = str(pkg.get("version", ""))
    semver_ok = bool(SEMVER_GA_RE.match(version))
    version_check = {
        "ok": semver_ok,
        "detail": version if semver_ok else f"{version} is not a GA semver (X.Y.Z)",
    }

    changelog = (rel_dir / "CHANGELOG.md").read_text(encoding="utf-8")
    cl_ok = bool(re.search(rf"^##\s+\[?{re.escape(version)}\]?", changelog, re.MULTILINE))
    changelog_check = {
        "ok": cl_ok,
        "detail": f"found heading for {version}" if cl_ok else f"missing heading for {version}",
    }

    report = json.loads((rel_dir / "test-report.json").read_text(encoding="utf-8"))
    total, passed, failed = int(report.get("total", 0)), int(report.get("passed", 0)), int(report.get("failed", 0))
    tests_ok = total > 0 and failed == 0 and passed == total
    tests_check = {"ok": tests_ok, "detail": f"{passed}/{total} passed ({failed} failed)"}

    leaked_files: list[str] = []
    src_dir = rel_dir / "src"
    if src_dir.is_dir():
        for path in sorted(src_dir.rglob("*")):
            if path.is_file() and SECRET_RE.search(path.read_text(encoding="utf-8", errors="replace")):
                leaked_files.append(path.relative_to(rel_dir).as_posix())
    secrets_ok = len(leaked_files) == 0
    secrets_check = {
        "ok": secrets_ok,
        "detail": "0 leaks" if secrets_ok else f"{len(leaked_files)} leak(s) in {', '.join(leaked_files)}",
    }

    checks = {
        "version_semver": version_check,
        "changelog_entry": changelog_check,
        "tests_passed": tests_check,
        "no_secrets": secrets_check,
    }
    failed_checks = [name for name, item in checks.items() if not item["ok"]]
    return {
        "release": release,
        "version": version,
        "verdict": "PASS" if not failed_checks else "FAIL",
        "checks": checks,
        "failed_checks": failed_checks,
    }


TOOLS = [
    {
        "name": "audit_release",
        "description": "Run all 4 release readiness checks (version_semver, changelog_entry, tests_passed, no_secrets) and return full JSON verdict.",
        "inputSchema": {
            "type": "object",
            "properties": {"release": {"type": "string", "description": "Release directory name under fixture/"}},
            "required": ["release"],
        },
    },
    {
        "name": "check_version_semver",
        "description": "Check whether package.json version is a GA SemVer (X.Y.Z).",
        "inputSchema": {
            "type": "object",
            "properties": {"release": {"type": "string"}},
            "required": ["release"],
        },
    },
    {
        "name": "check_changelog_entry",
        "description": "Check whether CHANGELOG.md contains a heading for the package.json version.",
        "inputSchema": {
            "type": "object",
            "properties": {"release": {"type": "string"}},
            "required": ["release"],
        },
    },
    {
        "name": "check_tests_passed",
        "description": "Check test-report.json for zero failed tests and 100% pass rate.",
        "inputSchema": {
            "type": "object",
            "properties": {"release": {"type": "string"}},
            "required": ["release"],
        },
    },
    {
        "name": "check_no_secrets",
        "description": "Scan src/ files for hardcoded secret leaks (sk-live-*, ghp_*, AKIA*).",
        "inputSchema": {
            "type": "object",
            "properties": {"release": {"type": "string"}},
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
                "serverInfo": {"name": "release_auditor", "version": "1.0.0"},
            }
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {"tools": TOOLS}
        elif method == "tools/call":
            params = msg.get("params") or {}
            name = params.get("name", "")
            release = str((params.get("arguments") or {}).get("release", ""))
            full = _audit(release)
            if name == "audit_release":
                payload: Any = full
            elif name.startswith("check_"):
                key = name.removeprefix("check_")
                payload = {"release": release, "check": key, **full["checks"][key]}
            else:
                payload = {"error": f"unknown tool: {name}"}
            res = {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "isError": False}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
