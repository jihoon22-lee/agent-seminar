"""최소 로컬 stdio MCP 서버 (Python 표준 라이브러리만 사용) — opencode v2 Code Mode 데모."""
from __future__ import annotations

import json
import sys

TERMS = {
    "ADR": "Architecture Decision Record: 중요한 설계 결정을 배경·선택지·결과와 함께 1장으로 남기는 문서.",
    "SLO": "Service Level Objective: 팀이 목표로 삼는 서비스 신뢰성 지표(예: 월간 가용성 99.9%).",
    "롤백": "배포에 문제가 생겼을 때 직전의 정상 버전으로 되돌리는 절차.",
}


def handle(msg: dict) -> dict | None:
    mid = msg.get("id")
    method = msg.get("method")
    if method == "initialize":
        ver = msg.get("params", {}).get("protocolVersion", "2025-11-25")
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": ver,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "glossary-v2", "version": "1.0.0"},
        }}
    if method == "notifications/initialized" or mid is None:
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": [
            {
                "name": "lookup_term",
                "description": "팀 용어집에서 용어의 정의를 조회한다.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"term": {"type": "string", "description": "찾을 용어"}},
                    "required": ["term"],
                },
            },
            {
                "name": "list_terms",
                "description": "용어집에 등록된 모든 용어 이름을 반환한다.",
                "inputSchema": {"type": "object", "properties": {}},
            },
        ]}}
    if method == "tools/call":
        params = msg.get("params", {})
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "list_terms":
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": ", ".join(TERMS.keys())}],
                "isError": False,
            }}
        if name == "lookup_term":
            q = str(args.get("term", "")).strip()
            for k, v in TERMS.items():
                if k.lower() == q.lower():
                    return {"jsonrpc": "2.0", "id": mid, "result": {
                        "content": [{"type": "text", "text": f"{k}: {v}"}],
                        "isError": False,
                    }}
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "content": [{"type": "text", "text": f"'{q}' 용어를 찾지 못했습니다. 가능: {', '.join(TERMS)}"}],
                "isError": True,
            }}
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
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
