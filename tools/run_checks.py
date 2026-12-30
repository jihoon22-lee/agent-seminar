"""Run example check.py suites across all harnesses and print a summary table.

    python3 tools/run_checks.py                  # run checks for all available harnesses
    python3 tools/run_checks.py opencode-v2      # only opencode-v2 examples
    python3 tools/run_checks.py pi               # only pi examples
    python3 tools/run_checks.py omp              # only omp examples
    python3 tools/run_checks.py opencode-v1      # opencode-v1 (static check if v1 bin absent)
    python3 tools/run_checks.py --model          # also enable real model checks
"""
from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

ROOT = Path(__file__).resolve().parents[1]
HARNESSES = ["opencode-v2", "pi", "omp", "opencode-v1"]


def detect_version(bin_name: str, env_var: str) -> str | None:
    exe = os.environ.get(env_var) or shutil.which(bin_name)
    if not exe:
        return None
    try:
        proc = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
        out = (proc.stdout or proc.stderr).strip()
        return out.splitlines()[0] if out else None
    except Exception:  # noqa: BLE001
        return None


def v1_runtime_available() -> tuple[bool, str]:
    if os.environ.get("OPENCODE_V1_BIN"):
        ver = detect_version("opencode", "OPENCODE_V1_BIN")
        return True, f"OPENCODE_V1_BIN ({ver or 'custom'})"
    ver = detect_version("opencode", "OPENCODE_BIN")
    if ver and (ver.startswith("1.") or "v1." in ver):
        return True, ver
    return False, ver or "not installed"


def static_check_v1(check_path: Path) -> tuple[bool, str]:
    """Static syntax & JSON integrity check for archived v1 examples when v1 binary is absent."""
    ex_dir = check_path.parent
    errors: list[str] = []
    for py in ex_dir.glob("*.py"):
        try:
            ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
        except SyntaxError as exc:
            errors.append(f"{py.name}: {exc}")
    for jf in ex_dir.glob("*.json"):
        try:
            json.loads(jf.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{jf.name}: {exc}")
    return (len(errors) == 0, "; ".join(errors))


def discover_checks(filters: list[str]) -> list[tuple[str, Path]]:
    found: list[tuple[str, Path]] = []
    for harness in HARNESSES:
        base = ROOT / "examples" / harness
        if not base.exists():
            continue
        for check_py in sorted(base.rglob("check.py")):
            rel = check_py.parent.relative_to(ROOT).as_posix()
            if not filters or any((harness == f if f in HARNESSES else f in rel) for f in filters):
                found.append((harness, check_py))
    return found


def main() -> int:
    filters = [a.replace("\\", "/").rstrip("/") for a in sys.argv[1:] if not a.startswith("--")]
    env = dict(os.environ, PYTHONUTF8="1")
    if "--model" in sys.argv:
        env["AGENT_SEMINAR_MODEL_CHECKS"] = "1"

    checks = discover_checks(filters)
    if not checks:
        print("No matching check.py files found.", file=sys.stderr)
        return 1

    v1_ok, v1_info = v1_runtime_available()
    v1_warned = False

    if any(h == "opencode-v1" for h, _ in checks) and v1_ok:
        sys.path.insert(0, str(ROOT / "tools"))
        import octest
        octest.registry_reachable()
        env["AGENT_SEMINAR_REGISTRY"] = os.environ.get("AGENT_SEMINAR_REGISTRY", "ok")

    rows: list[tuple[str, str, float]] = []
    for harness, path in checks:
        rel = path.parent.relative_to(ROOT).as_posix()
        started = time.time()
        if harness == "opencode-v1" and not v1_ok:
            if not v1_warned:
                print(
                    f"\n[INFO] opencode-v1 런타임 검사 건너뜀 (감지된 opencode: {v1_info}; "
                    "v1 바이너리 검증은 OPENCODE_V1_BIN 지정). 정적 구문/JSON 무결성만 확인합니다.",
                    flush=True,
                )
                v1_warned = True
            ok, err = static_check_v1(path)
            status = "STAT" if ok else "FAIL"
            if not ok:
                print(f"[FAIL] {rel}: {err}", flush=True)
            rows.append((rel, status, time.time() - started))
            continue

        print(f"\n### {rel}", flush=True)
        proc = subprocess.run([sys.executable, str(path)], cwd=str(path.parent), env=env)
        rows.append((rel, "OK  " if proc.returncode == 0 else "FAIL", time.time() - started))

    print("\n== summary")
    for rel, status, secs in rows:
        print(f"  {status} {rel} ({secs:.1f}s)")
    failed = [r for r in rows if r[1] == "FAIL"]
    skipped_rt = [r for r in rows if r[1] == "STAT"]
    print(f"== {len(rows)} examples, {len(failed)} failed, {len(skipped_rt)} static-only (v1 archive)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
