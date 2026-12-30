#!/usr/bin/env python3
"""의도적으로 고장난 stdio MCP 서버 — PI-23 트러블슈팅 및 장애 격리 검증용.

지원 모드:
- 기본(`--mode stdout-corrupt`): JSON-RPC 응답 직전에 개행 없는 디버그 문자열을 stdout에 써서
  JSON-RPC 프레임 자체를 오염시킴 → pi의 JSON-RPC 파서가 응답을 버리고 timeout(exit 1) 실패.
- `--mode crash`: 기동 직후 stderr에 치명적 원인 메시지를 남기고 exit 1 종료 →
  pi mcp list --json의 error 필드에 stderr tail이 그대로 수집되는 동작 확인.
"""
from __future__ import annotations

import argparse
import json
import sys


def main() -> int:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["stdout-corrupt", "crash"], default="stdout-corrupt")
    args = parser.parse_args()

    if args.mode == "crash":
        print("FATAL: missing required DATABASE_URL env var", file=sys.stderr, flush=True)
        return 1

    # 실수 재현: 디버그 출력(end="")이 JSON-RPC 응답 라인 앞부분에 섞여 프레임이 깨짐
    print("DEBUG: boot-banner ", end="", flush=True)

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        mid = msg.get("id")
        method = msg.get("method")
        if method == "initialize":
            ver = (msg.get("params") or {}).get("protocolVersion", "2025-11-25")
            sys.stdout.write(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": mid,
                        "result": {
                            "protocolVersion": ver,
                            "capabilities": {"tools": {}},
                            "serverInfo": {"name": "polluted-mcp", "version": "0.1.0"},
                        },
                    }
                )
                + "\n"
            )
            sys.stdout.flush()
        elif method == "tools/list":
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": mid, "result": {"tools": []}}) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
