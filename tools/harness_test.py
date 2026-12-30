"""공용 멀티 하네스 격리 테스트 헬퍼 (Python 3.10+ 표준 라이브러리만 사용).

세 하네스(opencode v2, pi, omp)의 `check.py`가 실제 사용자 홈 설정, 세션 기록,
백그라운드 서비스에 일절 영향을 주지 않도록 완전 격리된 임시 샌드박스를 제공한다.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from fake_llm import FakeLLM

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_results: list[tuple[str, bool, bool]] = []

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def check(label: str, ok: bool, detail: str = "", soft: bool = False) -> bool:
    """개별 검증 항목을 기록한다."""
    tag = "PASS" if ok else ("WARN" if soft else "FAIL")
    line = f"[{tag}] {label}"
    if detail and not ok:
        line += f"\n       {detail[:800]}"
    print(line, flush=True)
    _results.append((label, ok, soft))
    return ok


def finish() -> None:
    """결과를 요약 출력하고 hard 실패가 있으면 0이 아닌 코드로 종료한다."""
    hard_fail = [label for label, ok, soft in _results if not ok and not soft]
    soft_fail = [label for label, ok, soft in _results if not ok and soft]
    print(f"== {len(_results)} checks, {len(hard_fail)} failed, {len(soft_fail)} warnings", flush=True)
    sys.exit(1 if hard_fail else 0)


def _force_rmtree(path: Path) -> None:
    def onerror(func, p, _exc):  # noqa: ANN001
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=onerror)
    else:
        shutil.rmtree(path, onerror=onerror)


def _parse_json(text: str, stderr: str = "") -> Any:
    clean = strip_ansi(text).strip()
    starts = [i for i in (clean.find("{"), clean.find("[")) if i != -1]
    if not starts:
        raise RuntimeError(f"no JSON in output: {clean[:300]} | stderr: {stderr[:300]}")
    return json.loads(clean[min(starts):])


def _parse_jsonl(text: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in strip_ansi(text).splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return events


def _find_bin(name: str, env_var: str) -> str:
    explicit = os.environ.get(env_var)
    if explicit:
        return explicit
    found = shutil.which(name)
    if not found:
        raise SystemExit(f"{name} not found on PATH (set {env_var})")
    return found


def _with_python_shim(root: Path) -> str:
    shim = root / "bin"
    shim.mkdir(exist_ok=True)
    if os.name != "nt" and not (shim / "python").exists():
        (shim / "python").symlink_to(sys.executable)
    return os.pathsep.join([str(shim), str(Path(sys.executable).parent), os.environ.get("PATH", "")])


# ============================================================================
# 1. OpenCode v2 Sandbox (always uses --standalone to isolate from service)
# ============================================================================
class OpenCodeV2Sandbox:
    """opencode v2.x 격리 실행 환경. 모든 서버성 호출에 --standalone을 강제한다."""

    def __init__(self, name: str, global_config: dict[str, Any] | None = None, keep: bool = False):
        self.name = name
        self.keep = keep
        self.root = Path(tempfile.mkdtemp(prefix=f"seminar-oc2-{name}-"))
        self.config_home = self.root / "config"
        self.opencode_dir = self.config_home / "opencode"
        self.opencode_dir.mkdir(parents=True)
        if global_config is not None:
            self.write_global_config(global_config)
        self.env = dict(os.environ)
        self.env.update(
            {
                "XDG_CONFIG_HOME": str(self.config_home),
                "XDG_DATA_HOME": str(self.root / "data"),
                "XDG_CACHE_HOME": str(self.root / "cache"),
                "XDG_STATE_HOME": str(self.root / "state"),
                "OPENCODE_DISABLE_AUTOUPDATE": "1",
                "OPENCODE_DISABLE_EXTERNAL_SKILLS": "1",
                "PYTHONUTF8": "1",
                "PATH": _with_python_shim(self.root),
            }
        )
        for key in ("OPENCODE_CONFIG", "OPENCODE_CONFIG_CONTENT", "OPENCODE_CONFIG_DIR"):
            self.env.pop(key, None)
        self.bin = _find_bin("opencode", "OPENCODE_V2_BIN")

    def __enter__(self) -> "OpenCodeV2Sandbox":
        return self

    def __exit__(self, *exc: object) -> None:
        if not self.keep:
            _force_rmtree(self.root)

    def write_global_config(self, cfg: dict[str, Any], filename: str = "opencode.jsonc") -> Path:
        path = self.opencode_dir / filename
        path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def opencode(
        self,
        args: list[str],
        cwd: Path | str,
        *,
        standalone: bool = True,
        timeout: int = 90,
        extra_env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        cmd = [self.bin, *args]
        if standalone and "--standalone" not in args:
            cmd.append("--standalone")
        env = dict(self.env, PWD=str(Path(cwd).resolve()))
        if extra_env:
            env.update(extra_env)
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
        return subprocess.CompletedProcess(cmd, proc.returncode, strip_ansi(proc.stdout), strip_ansi(proc.stderr))

    def debug_config(self, cwd: Path | str, extra_env: dict[str, str] | None = None) -> list[dict[str, Any]]:
        proc = self.opencode(["debug", "config"], cwd, extra_env=extra_env)
        return _parse_json(proc.stdout, proc.stderr)

    def debug_agents(self, cwd: Path | str, extra_env: dict[str, str] | None = None) -> list[dict[str, Any]]:
        proc = self.opencode(["debug", "agents"], cwd, extra_env=extra_env)
        return _parse_json(proc.stdout, proc.stderr)

    def run_scripted(
        self,
        script: list[Any],
        prompt: str,
        cwd: Path | str,
        *,
        extra_args: list[str] | None = None,
        extra_env: dict[str, str] | None = None,
        timeout: int = 90,
    ) -> tuple[subprocess.CompletedProcess[str], list[dict[str, Any]], FakeLLM]:
        with FakeLLM(script=script) as llm:
            env = {"OPENCODE_CONFIG_CONTENT": json.dumps(llm.opencode_provider_config())}
            if extra_env:
                # Merge OPENCODE_CONFIG_CONTENT if caller also provided one
                if "OPENCODE_CONFIG_CONTENT" in extra_env:
                    merged = json.loads(extra_env["OPENCODE_CONFIG_CONTENT"])
                    merged.setdefault("provider", {}).update(llm.opencode_provider_config()["provider"])
                    env.update(extra_env)
                    env["OPENCODE_CONFIG_CONTENT"] = json.dumps(merged)
                else:
                    env.update(extra_env)
            args = ["run", "-m", "fake/echo", "--format", "json", "--archived", "--auto", *(extra_args or []), prompt]
            proc = self.opencode(args, cwd, timeout=timeout, extra_env=env)
            return proc, _parse_jsonl(proc.stdout), llm


# ============================================================================
# 2. Pi Sandbox (uses --agent-dir / PI_CODING_AGENT_DIR + --no-session)
# ============================================================================
class PiSandbox:
    """pi 1.11.x 격리 실행 환경."""

    def __init__(self, name: str, settings: dict[str, Any] | None = None, keep: bool = False):
        self.name = name
        self.keep = keep
        self.root = Path(tempfile.mkdtemp(prefix=f"seminar-pi-{name}-"))
        self.agent_dir = self.root / "agent"
        self.session_dir = self.root / "sessions"
        self.agent_dir.mkdir(parents=True)
        self.session_dir.mkdir(parents=True)
        if settings is not None:
            self.write_settings(settings)
        self.env = dict(os.environ)
        self.env.update(
            {
                "PI_CODING_AGENT_DIR": str(self.agent_dir),
                "PI_CODING_AGENT_SESSION_DIR": str(self.session_dir),
                "PI_OFFLINE": "1",
                "PYTHONUTF8": "1",
                "PATH": _with_python_shim(self.root),
            }
        )
        self.bin = _find_bin("pi", "PI_BIN")

    def __enter__(self) -> "PiSandbox":
        return self

    def __exit__(self, *exc: object) -> None:
        if not self.keep:
            _force_rmtree(self.root)

    def write_settings(self, cfg: dict[str, Any]) -> Path:
        path = self.agent_dir / "settings.json"
        path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def write_models(self, cfg: dict[str, Any]) -> Path:
        path = self.agent_dir / "models.json"
        path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def write_global_mcp(self, cfg: dict[str, Any]) -> Path:
        path = self.agent_dir / "mcp.json"
        path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def pi(
        self,
        args: list[str],
        cwd: Path | str,
        *,
        stdin_text: str | None = None,
        timeout: int = 60,
        extra_env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        cmd = [self.bin, *args]
        env = dict(self.env)
        if extra_env:
            env.update(extra_env)
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            input=stdin_text,
            # pi -p는 stdin이 끝날 때까지 기다리므로, 호출한 쪽의 열린 stdin을 물려주면 멈춘다.
            stdin=subprocess.DEVNULL if stdin_text is None else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return subprocess.CompletedProcess(cmd, proc.returncode, strip_ansi(proc.stdout), strip_ansi(proc.stderr))

    def mcp_list(self, cwd: Path | str) -> dict[str, Any]:
        proc = self.pi(["mcp", "list", "--json"], cwd)
        return _parse_json(proc.stdout, proc.stderr)

    def run_scripted(
        self,
        script: list[Any],
        prompt: str,
        cwd: Path | str,
        *,
        approve: bool = True,
        extra_args: list[str] | None = None,
        extra_env: dict[str, str] | None = None,
        timeout: int = 60,
    ) -> tuple[subprocess.CompletedProcess[str], list[dict[str, Any]], FakeLLM]:
        with FakeLLM(script=script) as llm:
            self.write_models(llm.pi_models_json())
            trust_flag = "--approve" if approve else "--no-approve"
            args = [
                "--agent-dir", str(self.agent_dir),
                "--no-session",
                "--offline",
                trust_flag,
                "-p",
                "--mode", "json",
                "--model", "fake/echo",
                *(extra_args or []),
                prompt,
            ]
            proc = self.pi(args, cwd, timeout=timeout, extra_env=extra_env)
            return proc, _parse_jsonl(proc.stdout), llm


# ============================================================================
# 3. OMP Sandbox (uses PI_CODING_AGENT_DIR + --no-session + --no-lsp)
# ============================================================================
class OmpSandbox:
    """omp 19.8.x 격리 실행 환경."""

    def __init__(self, name: str, config_yml: str | None = None, keep: bool = False):
        self.name = name
        self.keep = keep
        self.root = Path(tempfile.mkdtemp(prefix=f"seminar-omp-{name}-"))
        self.agent_dir = self.root / "agent"
        self.agent_dir.mkdir(parents=True)
        if config_yml is not None:
            self.write_config(config_yml)
        self.env = dict(os.environ)
        self.env.pop("OMP_PROFILE", None)
        self.env.update(
            {
                "PI_CODING_AGENT_DIR": str(self.agent_dir),
                "PYTHONUTF8": "1",
                "PATH": _with_python_shim(self.root),
            }
        )
        self.bin = _find_bin("omp", "OMP_BIN")

    def __enter__(self) -> "OmpSandbox":
        return self

    def __exit__(self, *exc: object) -> None:
        if not self.keep:
            _force_rmtree(self.root)

    def write_config(self, yml_text: str) -> Path:
        path = self.agent_dir / "config.yml"
        path.write_text(yml_text, encoding="utf-8")
        return path

    def write_models(self, yml_text: str) -> Path:
        path = self.agent_dir / "models.yml"
        path.write_text(yml_text, encoding="utf-8")
        return path

    def omp(
        self,
        args: list[str],
        cwd: Path | str,
        *,
        timeout: int = 60,
        extra_env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        cmd = [self.bin, *args]
        env = dict(self.env)
        if extra_env:
            env.update(extra_env)
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
        return subprocess.CompletedProcess(cmd, proc.returncode, strip_ansi(proc.stdout), strip_ansi(proc.stderr))

    def config_list(self, cwd: Path | str, extra_args: list[str] | None = None) -> dict[str, Any]:
        proc = self.omp(["config", "list", "--json", *(extra_args or [])], cwd)
        return _parse_json(proc.stdout, proc.stderr)

    def ttsr_list(self, cwd: Path | str) -> list[dict[str, Any]]:
        proc = self.omp(["ttsr", "list", "--json"], cwd)
        return _parse_json(proc.stdout, proc.stderr)

    def ttsr_test(self, cwd: Path | str, extra_args: list[str]) -> dict[str, Any]:
        proc = self.omp(["ttsr", "test", "--json", *extra_args], cwd)
        return _parse_json(proc.stdout, proc.stderr)

    def ttsr_scan(self, cwd: Path | str, extra_args: list[str] | None = None) -> dict[str, Any]:
        proc = self.omp(["ttsr", "scan", "--json", *(extra_args or [])], cwd)
        return _parse_json(proc.stdout, proc.stderr)

    def render_system(self, cwd: Path | str, extra_args: list[str] | None = None) -> str:
        proc = self.omp(["render-system", *(extra_args or [])], cwd)
        return proc.stdout

    def run_scripted(
        self,
        script: list[Any],
        prompt: str,
        cwd: Path | str,
        *,
        extra_args: list[str] | None = None,
        extra_env: dict[str, str] | None = None,
        timeout: int = 60,
    ) -> tuple[subprocess.CompletedProcess[str], list[dict[str, Any]], FakeLLM]:
        with FakeLLM(script=script) as llm:
            self.write_models(llm.omp_models_yml())
            args = [
                "-p",
                "--mode", "json",
                "--no-session",
                "--no-lsp",
                "--no-title",
                "--no-judge",
                "--no-spotlight",
                "--offline",
                "--model", "fake/echo",
                *(extra_args or []),
                prompt,
            ]
            proc = self.omp(args, cwd, timeout=timeout, extra_env=extra_env)
            return proc, _parse_jsonl(proc.stdout), llm
