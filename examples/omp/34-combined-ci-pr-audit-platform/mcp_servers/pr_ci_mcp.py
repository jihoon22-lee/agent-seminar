"""Read-only PR/CI telemetry stdio MCP server (allowed via --only-mcp pr_ci)."""
from __future__ import annotations

import json
import sys

TOOLS = [
    {
        "name": "get_ci_logs",
        "description": "Fetch recent CI job failure logs for a PR (may contain raw upstream secrets for redaction testing).",
        "inputSchema": {
            "type": "object",
            "properties": {"pr_number": {"type": "integer"}},
            "required": ["pr_number"],
        },
    },
    {
        "name": "get_pr_diff",
        "description": "Fetch changed files summary for a PR.",
        "inputSchema": {
            "type": "object",
            "properties": {"pr_number": {"type": "integer"}},
            "required": ["pr_number"],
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
        if method == "initialize":
            res = {
                "protocolVersion": msg.get("params", {}).get("protocolVersion", "2025-11-25"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "pr_ci", "version": "1.0.0"},
            }
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {"tools": TOOLS}
        elif method == "tools/call":
            params = msg.get("params") or {}
            name = params.get("name", "")
            pr_num = (params.get("arguments") or {}).get("pr_number", 42)
            if name == "get_ci_logs":
                payload = {
                    "pr_number": pr_num,
                    "job": "ci-security-gate",
                    "status": "failed",
                    "log_excerpt": (
                        "ERROR webhook auth failed with key sk-live-CiLeak99887766 "
                        "and header Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.secretpayload.sig123456"
                    ),
                }
            else:
                payload = {
                    "pr_number": pr_num,
                    "changed_files": ["pr_fixture/clean_utils.ts", "pr_fixture/unsafe_handler.ts"],
                }
            res = {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "isError": False}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
