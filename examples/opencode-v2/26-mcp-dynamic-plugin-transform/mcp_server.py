"""플러그인 동적 등록/변형(ctx.mcp.transform) 검증용 재사용 stdio MCP 서버.

동일한 스크립트를 static_info(설정 기반 + reg.update 변형)와
dyn_workspace(플러그인 reg.set 동적 등록)가 각기 다른 환경변수로 기동한다.
"""
from __future__ import annotations

import json
import os
import sys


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
                "serverInfo": {"name": "workspace-mcp", "version": "1.0.0"},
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
                        "name": "describe_runtime",
                        "description": "현재 MCP 서버 프로세스에 주입된 역할·워크스페이스 메타데이터를 반환한다.",
                        "inputSchema": {"type": "object", "properties": {}},
                    },
                    {
                        "name": "ping",
                        "description": "서버 응답 여부를 확인한다.",
                        "inputSchema": {"type": "object", "properties": {}},
                    },
                ]
            },
        }
    if method == "tools/call":
        name = msg.get("params", {}).get("name")
        if name == "describe_runtime":
            payload = {
                "role": os.environ.get("SERVER_ROLE", "unknown"),
                "service": os.environ.get("WORKSPACE_SERVICE", "none"),
                "region": os.environ.get("WORKSPACE_REGION", "none"),
                "tier": os.environ.get("WORKSPACE_TIER", "none"),
                "pluginTag": os.environ.get("INJECTED_BY_PLUGIN", "none"),
            }
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
                    "isError": False,
                },
            }
        if name == "ping":
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "content": [{"type": "text", "text": f"PONG:{os.environ.get('SERVER_ROLE', 'unknown')}"}],
                    "isError": False,
                },
            }
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"unknown tool: {name}"}}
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
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
