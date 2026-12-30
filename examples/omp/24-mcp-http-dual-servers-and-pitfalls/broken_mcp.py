"""의도적으로 고장난 stdio MCP 서버 (장애 격리·stdout 오염 함정 검증용)."""
from __future__ import annotations

import argparse
import json
import sys


def init_result(req: dict) -> dict:
    """로그만 섞이지 않았다면 정상으로 받아들여질 initialize 응답."""
    if req.get("method") != "initialize":
        return {"tools": []}
    return {
        "protocolVersion": req.get("params", {}).get("protocolVersion", "2024-11-05"),
        "capabilities": {"tools": {}},
        "serverInfo": {"name": "broken", "version": "0.0.1"},
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Deliberately broken stdio MCP server for fault-isolation tests")
    ap.add_argument("--mode", choices=["stdout-corrupt", "crash"], default="crash")
    args = ap.parse_args()

    if args.mode == "stdout-corrupt":
        # 줄바꿈 없는 로그가 응답 앞에 붙으면 그 줄 전체가 JSON으로 해석되지 않는다.
        # (줄바꿈까지 있는 로그 한 줄은 omp 19.8.11이 무시하므로 고장이 드러나지 않는다.)
        for line in sys.stdin:
            req = json.loads(line)
            if req.get("id") is None:
                continue
            sys.stdout.write("[DEBUG] handling request... ")
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": init_result(req)}) + "\n")
            sys.stdout.flush()
        return 0

    sys.stderr.write("fatal: missing required UPSTREAM_DSN environment variable\n")
    sys.stderr.flush()
    return 1


if __name__ == "__main__":
    sys.exit(main())
