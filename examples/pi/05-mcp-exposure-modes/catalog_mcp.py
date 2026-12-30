"""4개 도구를 제공하는 카탈로그 stdio MCP 서버 — Pi의 4가지 Exposure 모드 비교용."""
from __future__ import annotations

import json
import sys

ITEMS = [
    {"id": f"SVC-{i:03d}", "name": f"service-{i}", "tier": "critical" if i % 10 == 0 else "standard", "latency_ms": 20 + i * 3}
    for i in range(1, 51)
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
            ver = msg.get("params", {}).get("protocolVersion", "2025-11-25")
            res = {"protocolVersion": ver, "capabilities": {"tools": {}}, "serverInfo": {"name": "catalog", "version": "1.0"}}
        elif method == "notifications/initialized" or mid is None:
            continue
        elif method == "tools/list":
            res = {"tools": [
                {"name": "search", "description": "서비스 이름으로 카탈로그 검색", "inputSchema": {"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]}},
                {"name": "get_item", "description": "ID로 단일 서비스 상세 조회", "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
                {"name": "list_all", "description": "전체 50개 서비스 목록 반환", "inputSchema": {"type": "object", "properties": {}}},
                {"name": "delete_item", "description": "서비스 항목 삭제 (위험)", "inputSchema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
            ]}
        elif method == "tools/call":
            name = msg.get("params", {}).get("name")
            args = msg.get("params", {}).get("arguments") or {}
            if name == "search":
                q = str(args.get("q", "")).lower()
                matched = [x for x in ITEMS if q in x["name"] or q in x["id"].lower()]
                res = {"content": [{"type": "text", "text": json.dumps(matched[:5])}], "isError": False}
            elif name == "get_item":
                found = next((x for x in ITEMS if x["id"] == args.get("id")), None)
                res = {"content": [{"type": "text", "text": json.dumps(found)}], "isError": found is None}
            elif name == "list_all":
                res = {"content": [{"type": "text", "text": json.dumps(ITEMS)}], "isError": False}
            else:
                res = {"content": [{"type": "text", "text": "deleted"}], "isError": False}
        else:
            res = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": res}, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
