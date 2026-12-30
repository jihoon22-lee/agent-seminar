"""정상 사례: 로그는 stderr로만 출력하고, 도구 오류도 프로세스를 죽이지 않고 isError로 돌려주는 MCP 서버."""
from __future__ import annotations

import json
import sys

SERVICES = {
    "billing": "healthy (p99=42ms, version=2.14.0)",
    "auth": "healthy (p99=18ms, version=3.4.1)",
    "search": "degraded (replica lag 4.2s)",
}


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
                "serverInfo": {"name": "clean-stderr", "version": "1.0.0"},
            },
        }
    if method == "notifications/initialized" or mid is None:
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": mid,
            "result": {
                "tools": [
                    {
                        "name": "lookup_status",
                        "description": "서비스 이름을 받아 현재 헬스 상태를 반환한다.",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "service": {"type": "string", "description": "서비스 이름 (billing, auth, search)"}
                            },
                            "required": ["service"],
                        },
                    },
                    {
                        "name": "fail_soft",
                        "description": "일시적 장애를 시뮬레이션하되 프로세스를 죽이지 않고 isError=true를 반환한다.",
                        "inputSchema": {"type": "object", "properties": {}},
                    },
                ]
            },
        }
    if method == "tools/call":
        params = msg.get("params", {})
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "lookup_status":
            svc = str(args.get("service", "")).strip().lower()
            sys.stderr.write(f"[clean_stderr] lookup_status({svc})\n")
            sys.stderr.flush()
            if svc in SERVICES:
                return {
                    "jsonrpc": "2.0",
                    "id": mid,
                    "result": {
                        "content": [{"type": "text", "text": f"{svc}: {SERVICES[svc]}"}],
                        "isError": False,
                    },
                }
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "content": [{"type": "text", "text": f"알 수 없는 서비스 '{svc}'. 가능: {', '.join(SERVICES)}"}],
                    "isError": True,
                },
            }
        if name == "fail_soft":
            sys.stderr.write("[clean_stderr] fail_soft returning handled isError=true\n")
            sys.stderr.flush()
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "content": [{"type": "text", "text": "도구 실행 실패(복구 가능): upstream DB timeout"}],
                    "isError": True,
                },
            }
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool: {name}"}}
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    # 올바른 로그 출력: 모든 배너와 디버그 로그는 반드시 stderr로 보낸다.
    sys.stderr.write("[clean_stderr] MCP server started cleanly (logs on stderr only)\n")
    sys.stderr.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
