"""Minimal stdio MCP server bundled inside the local --plugin-dir plugin."""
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
            res = {
                "protocolVersion": msg.get("params", {}).get("protocolVersion", "2025-11-25"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "healthmcp", "version": "1.0.0"},
            }
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {
                "tools": [
                    {
                        "name": "health",
                        "description": "Return service health status from acme-kit plugin MCP server",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"service": {"type": "string"}},
                            "required": ["service"],
                        },
                    }
                ]
            }
        elif method == "tools/call":
            args = msg.get("params", {}).get("arguments") or {}
            service = str(args.get("service", "unknown"))
            payload = {"plugin": "acme-kit", "mcp": "healthmcp", "service": service, "healthy": True}
            res = {"content": [{"type": "text", "text": json.dumps(payload)}], "isError": False}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
