"""6개 도구를 제공하는 릴리스 감사 stdio MCP 서버 (Way 2: QuickJS Codemode MCP)."""
from __future__ import annotations

import json
import pathlib
import re
import sys

SEMVER_GA_RE = re.compile(r"^\d+\.\d+\.\d+$")
SECRET_RE = re.compile(r"sk-live-[A-Za-z0-9]{8,}")
FIXTURE_ROOT = (pathlib.Path(__file__).resolve().parent.parent / "fixture").resolve()


def _check_version(target: pathlib.Path) -> tuple[str, dict]:
    pkg = json.loads((target / "package.json").read_text(encoding="utf-8"))
    version = str(pkg.get("version", ""))
    ok = bool(SEMVER_GA_RE.match(version))
    return version, {"ok": ok, "detail": version if ok else f"non-GA version: {version}"}


def _check_changelog(target: pathlib.Path, version: str) -> dict:
    changelog = (target / "CHANGELOG.md").read_text(encoding="utf-8")
    heading = f"## [{version}]"
    ok = heading in changelog
    return {"ok": ok, "detail": f"found {heading}" if ok else f"missing {heading}"}


def _check_tests(target: pathlib.Path) -> dict:
    tests = json.loads((target / "test-report.json").read_text(encoding="utf-8"))
    total, passed, failed = int(tests.get("total", 0)), int(tests.get("passed", 0)), int(tests.get("failed", 0))
    ok = total > 0 and failed == 0 and passed == total
    return {"ok": ok, "detail": f"{passed}/{total} passed" if ok else f"{passed}/{total} passed ({failed} failed)"}


def _check_secrets(target: pathlib.Path) -> dict:
    leak_files: list[str] = []
    leak_count = 0
    for fp in sorted((target / "src").rglob("*")):
        if fp.is_file():
            matches = SECRET_RE.findall(fp.read_text(encoding="utf-8"))
            if matches:
                leak_count += len(matches)
                leak_files.append(fp.relative_to(target).as_posix())
    ok = leak_count == 0
    return {"ok": ok, "detail": "0 leaks" if ok else f"{leak_count} leak in {', '.join(leak_files)}"}


def audit_release(release: str) -> dict:
    target = FIXTURE_ROOT / release
    version, ver_res = _check_version(target)
    checks = {
        "version_semver": ver_res,
        "changelog_entry": _check_changelog(target, version),
        "tests_passed": _check_tests(target),
        "no_secrets": _check_secrets(target),
    }
    failed_checks = [k for k, v in checks.items() if not v["ok"]]
    return {
        "release": release,
        "verdict": "PASS" if not failed_checks else "FAIL",
        "checks": checks,
        "failed_checks": failed_checks,
    }


TOOLS = [
    {
        "name": "list_releases",
        "description": "감사 가능한 릴리스 후보 디렉터리 목록 반환",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "check_version",
        "description": "package.json의 GA semver 버전 형식 검증",
        "inputSchema": {"type": "object", "properties": {"release": {"type": "string"}}, "required": ["release"]},
    },
    {
        "name": "check_changelog",
        "description": "CHANGELOG.md 내 대상 버전 섹션 존재 여부 검증",
        "inputSchema": {"type": "object", "properties": {"release": {"type": "string"}}, "required": ["release"]},
    },
    {
        "name": "check_tests",
        "description": "test-report.json의 전체 테스트 통과 여부 검증",
        "inputSchema": {"type": "object", "properties": {"release": {"type": "string"}}, "required": ["release"]},
    },
    {
        "name": "check_secrets",
        "description": "src/ 하위 파일 내 하드코딩된 API 시크릿 유출 검사",
        "inputSchema": {"type": "object", "properties": {"release": {"type": "string"}}, "required": ["release"]},
    },
    {
        "name": "audit_release",
        "description": "4가지 항목(버전·체인지로그·테스트·시크릿)을 종합해 PASS/FAIL 판정 반환",
        "inputSchema": {"type": "object", "properties": {"release": {"type": "string"}}, "required": ["release"]},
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
            ver = msg.get("params", {}).get("protocolVersion", "2025-11-25")
            res = {"protocolVersion": ver, "capabilities": {"tools": {}}, "serverInfo": {"name": "release-auditor", "version": "1.0"}}
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {"tools": TOOLS}
        elif method == "tools/call":
            name = msg.get("params", {}).get("name")
            args = msg.get("params", {}).get("arguments") or {}
            rel = str(args.get("release", ""))
            if name == "list_releases":
                payload = sorted(p.name for p in FIXTURE_ROOT.iterdir() if p.is_dir())
            elif name == "check_version":
                _, payload = _check_version(FIXTURE_ROOT / rel)
            elif name == "check_changelog":
                ver, _ = _check_version(FIXTURE_ROOT / rel)
                payload = _check_changelog(FIXTURE_ROOT / rel, ver)
            elif name == "check_tests":
                payload = _check_tests(FIXTURE_ROOT / rel)
            elif name == "check_secrets":
                payload = _check_secrets(FIXTURE_ROOT / rel)
            elif name == "audit_release":
                payload = audit_release(rel)
            else:
                payload = {"error": f"unknown tool: {name}"}
            res = {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "isError": False}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
