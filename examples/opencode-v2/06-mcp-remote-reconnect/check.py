"""V2-06 검증: 원격 Streamable HTTP MCP 인증 및 서버 재시작 후 재연결 확인."""
import json
import os
import pathlib
import socket
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_remote(port: int, boot_id: str, token: str) -> subprocess.Popen:
    env = dict(os.environ, TEAM_MCP_TOKEN=token, SERVER_BOOT_ID=boot_id)
    proc = subprocess.Popen(
        [sys.executable, str(HERE / "remote_server.py"), str(port)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    # Wait for listener
    for _ in range(30):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return proc
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("remote MCP server did not start")


port = free_port()
token = "seminar-token-v2"

with OpenCodeV2Sandbox("v2-06") as sb:
    proj = sb.root / "proj"
    proj.mkdir()
    (proj / "opencode.jsonc").write_text(json.dumps({
        "$schema": "https://opencode.ai/config.json",
        "mcp": {
            "servers": {
                "team": {
                    "type": "remote",
                    "url": f"http://127.0.0.1:{port}/mcp",
                    "oauth": False,
                    "headers": {"Authorization": "Bearer {env:TEAM_MCP_TOKEN}"},
                }
            }
        },
    }), encoding="utf-8")

    # 1. 첫 번째 서버 인스턴스(boot-1)에 정상 연결
    srv1 = start_remote(port, "boot-1", token)
    try:
        proc, events, llm = sb.run_scripted(
            [("tool", "execute", {"code": "return await tools.team.service_health({});"}), "OK1"],
            "check health 1",
            proj,
            extra_env={"TEAM_MCP_TOKEN": token},
        )
        check("원격 MCP 1차 호출 정상 종료", proc.returncode == 0, proc.stderr[-400:])
        check("boot-1 인스턴스 응답 수신", any("boot-1" in r for r in llm.tool_results()), str(llm.tool_results()))
    finally:
        srv1.terminate()
        srv1.wait(timeout=5)

    # 2. 서버를 새 인스턴스(boot-2)로 재시작해도 동일 설정으로 자동 연결
    srv2 = start_remote(port, "boot-2", token)
    try:
        proc2, events2, llm2 = sb.run_scripted(
            [("tool", "execute", {"code": "return await tools.team.service_health({});"}), "OK2"],
            "check health 2",
            proj,
            extra_env={"TEAM_MCP_TOKEN": token},
        )
        check("서버 재시작 후 원격 MCP 2차 호출 정상 종료", proc2.returncode == 0, proc2.stderr[-400:])
        check("boot-2 인스턴스 응답 수신", any("boot-2" in r for r in llm2.tool_results()), str(llm2.tool_results()))

        # 3. 잘못된 토큰이면 인증 실패(401)로 도구 결과를 받지 못함
        proc3, events3, llm3 = sb.run_scripted(
            [("tool", "execute", {"code": "return await tools.team.service_health({});"}), "OK3"],
            "check bad token",
            proj,
            extra_env={"TEAM_MCP_TOKEN": "wrong-token"},
        )
        check("잘못된 토큰으로는 boot-2 데이터를 읽지 못함",
              not any("boot-2" in r for r in llm3.tool_results()),
              str(llm3.tool_results()))
    finally:
        srv2.terminate()
        srv2.wait(timeout=5)

finish()
