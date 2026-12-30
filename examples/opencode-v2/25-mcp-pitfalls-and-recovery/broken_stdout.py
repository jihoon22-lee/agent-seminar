"""고장 사례 1: stdout에 줄바꿈 없는 배너를 섞어 JSON-RPC 프레이밍을 깨뜨리는 stdio MCP 서버.

stdio MCP 프로토콜에서 stdout은 순수 줄 단위 JSON-RPC 메시지 전용이어야 한다.
아래처럼 디버그 배너를 stdout으로 출력하면 첫 JSON 응답 앞에 잡음이 붙어
클라이언트가 initialize 응답을 파싱하지 못하고 타임아웃(failed: Request timed out)된다.
"""
from __future__ import annotations

import json
import sys


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    # 의도된 실수: stderr가 아닌 stdout에 줄바꿈 없는 배너를 출력한다.
    sys.stdout.write("My MCP Server v1.0 starting... ")
    sys.stdout.flush()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        if msg.get("method") == "initialize":
            ver = msg.get("params", {}).get("protocolVersion", "2025-11-25")
            resp = {
                "jsonrpc": "2.0",
                "id": msg.get("id"),
                "result": {
                    "protocolVersion": ver,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "broken-stdout", "version": "1.0.0"},
                },
            }
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
