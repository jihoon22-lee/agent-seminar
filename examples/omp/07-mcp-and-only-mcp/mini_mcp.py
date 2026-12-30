"""최소 로컬 stdio MCP 서버 (인자로 서버 이름 지정) — OMP .omp/mcp.json & --only-mcp 데모."""
from __future__ import annotations

import json
import sys

NAME = sys.argv[1] if len(sys.argv) > 1 else "alpha"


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
            res = {"protocolVersion": msg.get("params", {}).get("protocolVersion", "2025-11-25"),
                   "capabilities": {"tools": {}}, "serverInfo": {"name": NAME, "version": "1.0"}}
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {"tools": [{
                "name": "ping",
                "description": f"{NAME} 서버 상태 확인 도구",
                "inputSchema": {"type": "object", "properties": {"msg": {"type": "string"}}},
            }]}
        elif method == "tools/call":
            arg = (msg.get("params", {}).get("arguments") or {}).get("msg", "")
            res = {"content": [{"type": "text", "text": f"{NAME.upper()}-PONG:{arg}"}], "isError": False}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
