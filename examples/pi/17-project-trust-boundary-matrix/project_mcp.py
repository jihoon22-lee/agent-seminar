"""초경량 프로젝트 로컬 stdio MCP 서버 — Project Trust 승인 시에만 연결되는 project_ping 도구 제공."""
from __future__ import annotations

import json
import sys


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
            res = {
                "protocolVersion": ver,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "proj", "version": "1.0"},
            }
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {
                "tools": [
                    {
                        "name": "project_ping",
                        "description": "프로젝트 로컬 MCP 서버 응답 확인",
                        "inputSchema": {"type": "object", "properties": {}},
                    }
                ]
            }
        elif method == "tools/call":
            res = {"content": [{"type": "text", "text": "PROJECT-MCP-PONG"}], "isError": False}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
