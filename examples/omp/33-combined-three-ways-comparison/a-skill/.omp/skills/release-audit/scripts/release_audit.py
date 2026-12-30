"""Way 1 (Skill + bash): 결정론적 4종 릴리스 준비 상태 감사 스크립트."""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
from typing import Any

SEMVER_GA_RE = re.compile(r"^\d+\.\d+\.\d+$")
SECRET_RE = re.compile(r"(?:sk-live-[A-Za-z0-9]{8,}|ghp_[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16})")
FIXTURE_ROOT = pathlib.Path(__file__).resolve().parents[5] / "fixture"


def audit_release(release: str, fixture_root: pathlib.Path = FIXTURE_ROOT) -> dict[str, Any]:
    rel_dir = fixture_root / release
    if not rel_dir.is_dir():
        raise FileNotFoundError(f"Release fixture not found: {rel_dir}")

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
    total = int(report.get("total", 0))
    passed = int(report.get("passed", 0))
    failed = int(report.get("failed", 0))
    tests_ok = total > 0 and failed == 0 and passed == total
    tests_check = {
        "ok": tests_ok,
        "detail": f"{passed}/{total} passed ({failed} failed)",
    }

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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--release", required=True)
    args = parser.parse_args()
    result = audit_release(args.release)
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
