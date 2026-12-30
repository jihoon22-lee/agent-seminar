"""안전 CLI 래퍼 stdio MCP 서버 — shell=False 고정, 옵션 주입(--)/경로 탈출(..)/셸 메타문자(;|&$><`) 엄격 차단."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
WORKSPACE = (HERE / "sample_workspace").resolve()
LINTER = (HERE / "mini_linter.py").resolve()
SAFE_REL_RE = re.compile(r"^[A-Za-z0-9_./-]+$")
SHELL_META_RE = re.compile(r"[;&|$`><\n\r]")


def _ok(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
        "structuredContent": data,
        "isError": False,
    }


def _err(message: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": message}], "isError": True}


def validate_rel_path(raw: str) -> tuple[Path | None, str | None]:
    if not isinstance(raw, str) or not raw.strip():
        return None, "파일 경로가 비어 있습니다."
    if raw.startswith("-"):
        return None, f"옵션 주입 거부: '{raw}'는 '-'로 시작할 수 없습니다."
    if SHELL_META_RE.search(raw):
        return None, f"허용되지 않는 셸 메타문자가 포함되어 있습니다: '{raw}'"
    if not SAFE_REL_RE.match(raw):
        return None, f"허용되지 않는 문자가 포함된 경로입니다: '{raw}'"
    p = Path(raw)
    if p.is_absolute() or ".." in p.parts:
        return None, f"경로 탈출 거부: 워크스페이스 상대 경로만 허용됩니다('{raw}')."
    resolved = (WORKSPACE / p).resolve()
    try:
        resolved.relative_to(WORKSPACE)
    except ValueError:
        return None, f"워크스페이스 밖의 경로는 검사할 수 없습니다: '{raw}'"
    if not resolved.is_file():
        avail = sorted(f.relative_to(WORKSPACE).as_posix() for f in WORKSPACE.rglob("*.py"))
        return None, f"파일 '{raw}'를 찾을 수 없습니다. 사용 가능한 파일: {avail}"
    return resolved, None


def handle_tool_call(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "list_files":
        files = sorted(f.relative_to(WORKSPACE).as_posix() for f in WORKSPACE.rglob("*.py"))
        return _ok({"files": files})

    if name == "scan_file":
        raw_file = str(args.get("file", ""))
        target, err = validate_rel_path(raw_file)
        if err or target is None:
            return _err(err or "유효하지 않은 경로입니다.")
        # 핵심 보안 원칙: 셸 경유 실행을 금지(shell=False 고정)하고 인자 배열 + '--' 구분자로 실행
        proc = subprocess.run(
            [sys.executable, str(LINTER), "--", str(target)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            shell=False,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0:
            return _err(f"린터 실행 오류(exit {proc.returncode}): {proc.stderr.strip()}")
        data = json.loads(proc.stdout)
        data["relative_path"] = target.relative_to(WORKSPACE).as_posix()
        return _ok(data)

    return _err(f"알 수 없는 도구: {name}")


TOOLS = [
    {
        "name": "list_files",
        "description": "sample_workspace 아래 검사 가능한 Python 서비스 파일 목록을 반환합니다.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "scan_file",
        "description": "지정한 상대 경로 파일에 대해 정적 분석 CLI를 안전하게(shell=False) 실행합니다.",
        "inputSchema": {
            "type": "object",
            "properties": {"file": {"type": "string", "description": "예: services/payment.py"}},
            "required": ["file"],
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
        if method == "notifications/initialized" or mid is None:
            continue
        if method == "initialize":
            res: dict[str, Any] = {
                "protocolVersion": msg.get("params", {}).get("protocolVersion", "2025-11-25"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "lintcli", "version": "1.0.0"},
            }
        elif method == "tools/list":
            res = {"tools": TOOLS}
        elif method == "tools/call":
            params = msg.get("params") or {}
            res = handle_tool_call(params.get("name", ""), params.get("arguments") or {})
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
