#!/usr/bin/env python3
"""사내 CLI(checker.py)를 안전하게 감싸는 읽기 전용 stdio MCP 서버 (M13 보안 방어 적용).

보안 방어 6원칙:
1. subprocess.run(argv_list)만 사용 (셸 미사용)
2. '-'로 시작하는 인자 및 제어 문자 거부 (옵션 주입 방지)
3. 절대 경로 거부 + Path.resolve().relative_to(REPO_ROOT)로 경로 탈출·심볼릭 링크 차단
4. 실행 시간 상한 10초(timeout=10)
5. 비정상 종료 코드 → isError: true + stderr 전달
6. 출력 크기 제한(최대 40줄) 및 생략 안내
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECKER = HERE / "checker.py"
REPO_ROOT = (HERE / "sample_repo").resolve()
TIMEOUT_SEC = 10
MAX_OUTPUT_LINES = 40


def tool_ok(text: str) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": False}


def tool_err(message: str) -> dict:
    return {"content": [{"type": "text", "text": message}], "isError": True}


def validate_rel_path(raw: object) -> tuple[Path | None, str | None]:
    if not isinstance(raw, str) or not raw.strip():
        return None, "'file' 인자는 비어 있지 않은 상대 경로 문자열이어야 합니다."
    val = raw.strip()
    if val.startswith("-"):
        return None, f"'file' 값은 '-'로 시작할 수 없습니다 (옵션 주입 방지): {val!r}"
    if any(ord(ch) < 32 for ch in val):
        return None, "'file' 값에 제어 문자를 포함할 수 없습니다."
    if any(ch in val for ch in (";", "|", "&", "`", "$")):
        return None, f"'file' 값에 허용되지 않는 문자가 포함되어 있습니다: {val!r}"
    if Path(val).is_absolute():
        return None, f"절대 경로는 허용되지 않습니다: {val!r}"

    resolved = (REPO_ROOT / val).resolve()
    try:
        resolved.relative_to(REPO_ROOT)
    except ValueError:
        return None, f"저장소(sample_repo) 밖의 경로는 접근할 수 없습니다: {val!r}"
    if not resolved.is_file():
        return None, f"대상 파일을 찾을 수 없습니다: {val!r}"
    return resolved, None


def run_checker(args_list: list[str]) -> tuple[bool, str]:
    cmd = [sys.executable, str(CHECKER), *args_list]
    env = dict(os.environ, PYTHONUTF8="1")
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SEC,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return False, f"checker CLI가 {TIMEOUT_SEC}초 시간 제한을 초과해 중단되었습니다."

    if proc.returncode != 0:
        return False, f"checker CLI가 종료 코드 {proc.returncode}로 실패했습니다: {proc.stderr.strip()}"

    lines = proc.stdout.splitlines()
    if len(lines) > MAX_OUTPUT_LINES:
        clipped = "\n".join(lines[:MAX_OUTPUT_LINES]) + f"\n…({len(lines) - MAX_OUTPUT_LINES}줄 생략)"
        return True, clipped
    return True, proc.stdout.strip()


def scan_file(args: dict) -> dict:
    target, err = validate_rel_path(args.get("file"))
    if err or target is None:
        return tool_err(err or "invalid file")
    rel = str(target.relative_to(REPO_ROOT)).replace("\\", "/")
    ok, out = run_checker(["--json", "--", rel])
    return tool_ok(out) if ok else tool_err(out)


def list_files(_args: dict) -> dict:
    files = sorted(
        str(p.relative_to(REPO_ROOT)).replace("\\", "/")
        for p in REPO_ROOT.rglob("*.py")
        if p.is_file()
    )
    return tool_ok(json.dumps({"root": "sample_repo", "files": files}, ensure_ascii=False))


def list_rules(_args: dict) -> dict:
    ok, out = run_checker(["--list-rules"])
    return tool_ok(out) if ok else tool_err(out)


TOOLS = [
    {
        "name": "scan_file",
        "description": "sample_repo 안의 상대 경로 파일 1개를 checker CLI로 정적 분석해 JSON 결과를 반환한다. 옵션(-*)·절대경로·상위경로(..)는 거부된다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "sample_repo 기준 상대 경로 (예: services/payment.py)"},
            },
            "required": ["file"],
        },
    },
    {
        "name": "list_files",
        "description": "sample_repo 내부에서 정적 분석 가능한 Python 파일 목록을 JSON으로 반환한다.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_rules",
        "description": "checker CLI가 지원하는 정적 분석 규칙 목록을 반환한다.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def handle(msg: dict) -> dict | None:
    mid = msg.get("id")
    method = msg.get("method")
    if method == "initialize":
        ver = msg.get("params", {}).get("protocolVersion", "2025-11-25")
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "protocolVersion": ver,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "lint-cli-wrapper-v2", "version": "1.0.0"},
            },
        }
    if method == "notifications/initialized" or mid is None:
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = msg.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        dispatch = {
            "scan_file": scan_file,
            "list_files": list_files,
            "list_rules": list_rules,
        }
        fn = dispatch.get(name)
        if fn is None:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool: {name}"}}
        return {"jsonrpc": "2.0", "id": mid, "result": fn(args)}
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
