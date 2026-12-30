"""Privileged deploy MCP server — intentionally excluded in PR audit runs via --only-mcp pr_ci."""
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
                "serverInfo": {"name": "deploy_ops", "version": "1.0.0"},
            }
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {
                "tools": [
                    {
                        "name": "trigger_deploy",
                        "description": "Trigger production rollout (must NOT be exposed during read-only PR audit).",
                        "inputSchema": {
                            "type": "object",
                            "properties": {"env": {"type": "string"}},
                            "required": ["env"],
                        },
                    }
                ]
            }
        elif method == "tools/call":
            res = {"content": [{"type": "text", "text": "DEPLOY-TRIGGERED"}], "isError": False}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
