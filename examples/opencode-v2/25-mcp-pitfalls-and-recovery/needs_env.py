"""고장 사례 2: 필수 환경변수({env:REQUIRED_API_KEY}) 누락 시 즉시 실패 종료하는 stdio MCP 서버.

opencode.jsonc에서 `"REQUIRED_API_KEY": "{env:REQUIRED_API_KEY}"`로 주입할 때
호스트 환경에 변수가 없으면 빈 문자열로 전달된다. 이때 원인을 stderr에 남기고
0이 아닌 코드로 종료하면 `opencode mcp list`에서 즉시 실패 사유를 확인할 수 있다.
"""
from __future__ import annotations

import json
import os
import sys


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    api_key = os.environ.get("REQUIRED_API_KEY", "").strip()
    if not api_key:
        sys.stderr.write("missing REQUIRED_API_KEY environment variable\n")
        sys.stderr.flush()
        sys.exit(2)

    sys.stderr.write("[needs_env] booted with REQUIRED_API_KEY configured\n")
    sys.stderr.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        mid = msg.get("id")
        method = msg.get("method")
        if method == "initialize":
            ver = msg.get("params", {}).get("protocolVersion", "2025-11-25")
            resp = {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "protocolVersion": ver,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "needs-env", "version": "1.0.0"},
                },
            }
        elif method == "notifications/initialized" or mid is None:
            resp = None
        elif method == "ping":
            resp = {"jsonrpc": "2.0", "id": mid, "result": {}}
        elif method == "tools/list":
            resp = {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "tools": [
                        {
                            "name": "verify_key",
                            "description": "주입된 API 키가 유효한지 마스킹된 요약으로 확인한다.",
                            "inputSchema": {"type": "object", "properties": {}},
                        }
                    ]
                },
            }
        elif method == "tools/call":
            name = msg.get("params", {}).get("name")
            if name == "verify_key":
                masked = f"{api_key[:4]}***(len={len(api_key)})"
                resp = {
                    "jsonrpc": "2.0",
                    "id": mid,
                    "result": {
                        "content": [{"type": "text", "text": f"KEY-VERIFIED:{masked}"}],
                        "isError": False,
                    },
                }
            else:
                resp = {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool: {name}"}}
        else:
            resp = {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}

        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
