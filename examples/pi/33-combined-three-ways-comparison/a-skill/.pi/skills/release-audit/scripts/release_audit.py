"""결정적 릴리스 준비 상태 점검 스크립트 (Way 1: Skill + bash)."""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

SEMVER_GA_RE = re.compile(r"^\d+\.\d+\.\d+$")
SECRET_RE = re.compile(r"sk-live-[A-Za-z0-9]{8,}")


def audit_release(fixture_root: pathlib.Path, release: str) -> dict:
    target = fixture_root / release
    pkg = json.loads((target / "package.json").read_text(encoding="utf-8"))
    version = str(pkg.get("version", ""))
    version_ok = bool(SEMVER_GA_RE.match(version))

    changelog = (target / "CHANGELOG.md").read_text(encoding="utf-8")
    heading = f"## [{version}]"
    changelog_ok = heading in changelog

    tests = json.loads((target / "test-report.json").read_text(encoding="utf-8"))
    total = int(tests.get("total", 0))
    passed = int(tests.get("passed", 0))
    failed = int(tests.get("failed", 0))
    tests_ok = total > 0 and failed == 0 and passed == total

    leak_files: list[str] = []
    leak_count = 0
    src_dir = target / "src"
    for fp in sorted(src_dir.rglob("*")):
        if fp.is_file():
            matches = SECRET_RE.findall(fp.read_text(encoding="utf-8"))
            if matches:
                leak_count += len(matches)
                leak_files.append(fp.relative_to(target).as_posix())
    secrets_ok = leak_count == 0

    checks = {
        "version_semver": {
            "ok": version_ok,
            "detail": version if version_ok else f"non-GA version: {version}",
        },
        "changelog_entry": {
            "ok": changelog_ok,
            "detail": f"found {heading}" if changelog_ok else f"missing {heading}",
        },
        "tests_passed": {
            "ok": tests_ok,
            "detail": f"{passed}/{total} passed" if tests_ok else f"{passed}/{total} passed ({failed} failed)",
        },
        "no_secrets": {
            "ok": secrets_ok,
            "detail": "0 leaks" if secrets_ok else f"{leak_count} leak in {', '.join(leak_files)}",
        },
    }
    failed_checks = [k for k, v in checks.items() if not v["ok"]]
    return {
        "release": release,
        "verdict": "PASS" if not failed_checks else "FAIL",
        "checks": checks,
        "failed_checks": failed_checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", required=True)
    parser.add_argument("--fixture-root", default="../fixture")
    args = parser.parse_args()
    result = audit_release(pathlib.Path(args.fixture_root).resolve(), args.release)
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
