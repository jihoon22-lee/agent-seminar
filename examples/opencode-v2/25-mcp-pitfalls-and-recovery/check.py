"""V2-25 검증: MCP 실전 장애(stdout 오염, {env:} 누락) 진단(opencode mcp list) 및 Code Mode 오류 복구."""
from __future__ import annotations

import json
import pathlib
import socket
import subprocess
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def probe_stdio_first_line(script: pathlib.Path) -> tuple[str, str]:
    """stdio MCP 서버를 직접 띄워 initialize 한 줄을 보내고 첫 stdout/stderr 줄을 확인한다."""
    init_req = json.dumps({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "probe", "version": "1"}},
    }) + "\n"
    proc = subprocess.run(
        [sys.executable, str(script)], input=init_req, capture_output=True, text=True, encoding="utf-8", timeout=5,
    )
    first_out = proc.stdout.splitlines()[0] if proc.stdout.splitlines() else ""
    return first_out, proc.stderr


def run_warm_server_mcp_list(
    sb: OpenCodeV2Sandbox,
    cwd: pathlib.Path,
    extra_env: dict[str, str] | None = None,
    script: list | None = None,
) -> tuple[str, list[str]]:
    """격리된 opencode serve 인스턴스를 띄워 세션을 초기화한 뒤 `opencode mcp list --server` 결과를 수집한다."""
    port = free_port()
    password = "seminar-v2-mcp-check"
    with FakeLLM(script=script or ["WARMUP-OK"]) as llm:
        srv_env = dict(
            sb.env,
            PWD=str(cwd.resolve()),
            OPENCODE_PASSWORD=password,
            OPENCODE_CONFIG_CONTENT=json.dumps(llm.opencode_provider_config()),
            **(extra_env or {}),
        )
        srv = subprocess.Popen(
            [sb.bin, "serve", "--port", str(port), "--hostname", "127.0.0.1"],
            cwd=str(cwd), env=srv_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            for _ in range(50):
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                        break
                except OSError:
                    time.sleep(0.1)
            url = f"http://127.0.0.1:{port}"
            auth_env = {"OPENCODE_PASSWORD": password}
            # v2.6.7은 첫 세션 턴에서 프로젝트 MCP 서버를 지연 연결(lazy-connect)한다.
            sb.opencode(
                ["run", "--server", url, "-m", "fake/echo", "--format", "json", "--archived", "--auto", "warmup"],
                cwd, standalone=False, extra_env=auth_env,
            )
            last_out = ""
            for delay in (0.4, 1.2, 1.5):
                time.sleep(delay)
                res = sb.opencode(["mcp", "list", "--server", url], cwd, standalone=False, extra_env=auth_env)
                last_out = res.stdout.strip()
                if "pending" not in last_out:
                    break
            return last_out, llm.tool_results()
        finally:
            srv.terminate()
            try:
                srv.wait(timeout=5)
            except subprocess.TimeoutExpired:
                srv.kill()


# 1. 직접 stdio 프로브: stdout 오염 vs stderr 분리 확인
broken_line, _ = probe_stdio_first_line(HERE / "broken_stdout.py")
clean_line, clean_err = probe_stdio_first_line(HERE / "clean_stderr.py")
check(
    "직접 프로브: broken_stdout.py 첫 줄은 배너가 섞여 유효한 JSON이 아님",
    broken_line.startswith("My MCP Server") and not broken_line.startswith("{"),
    broken_line,
)
check(
    "직접 프로브: clean_stderr.py는 stdout에 순수 JSON-RPC만, 배너 로그는 stderr로 분리 출력",
    clean_line.startswith("{") and json.loads(clean_line).get("id") == 1 and "stderr only" in clean_err,
    f"out={clean_line[:120]} | err={clean_err[:120]}",
)

with OpenCodeV2Sandbox("v2-25") as sb:
    # 2. 설정 계층(debug config)에서 세 MCP 서버가 정규화되는지 확인
    cfg_docs = sb.debug_config(HERE)
    proj_doc = next((d for d in cfg_docs if str(d.get("path", "")).endswith("opencode.jsonc")), {})
    servers = proj_doc.get("info", {}).get("mcp", {}).get("servers", {})
    check(
        "debug config에 broken_stdout, needs_env, clean_srv 3개 서버가 모두 등록됨",
        {"broken_stdout", "needs_env", "clean_srv"} <= set(servers.keys()),
        str(list(servers.keys())),
    )

    # 3. v2.6.7 지연 연결 특성 확인 + opencode mcp list --server 실전 진단(API 키 미설정)
    cold_list = sb.opencode(["mcp", "list"], HERE)
    check(
        "새 --standalone 인스턴스 직후 mcp list는 지연 초기화 특성으로 서버가 아직 기동 전임을 표시",
        cold_list.returncode == 0 and "No MCP servers configured" in cold_list.stdout,
        cold_list.stdout,
    )

    list_no_key, _ = run_warm_server_mcp_list(sb, HERE, extra_env={"REQUIRED_API_KEY": ""})
    check(
        "opencode mcp list 진단(키 누락): broken_stdout 타임아웃 실패, needs_env exit 2 실패, clean_srv 연결 성공",
        all(tok in list_no_key for tok in ("broken_stdout", "failed", "needs_env", "code 2", "clean_srv", "connected")),
        list_no_key,
    )

    # 4. REQUIRED_API_KEY 제공 시 needs_env가 즉시 복구되어 connected + 호출 성공
    list_with_key, key_results = run_warm_server_mcp_list(
        sb,
        HERE,
        extra_env={"REQUIRED_API_KEY": "live-demo-key-9876"},
        script=[("tool", "execute", {"code": "return await tools.needs_env.verify_key({});"}), "KEY-RECOVERED"],
    )
    check(
        "REQUIRED_API_KEY 설정 후 mcp list에서 needs_env가 connected로 복구되고 verify_key 호출 성공",
        any("needs_env" in line and "connected" in line for line in list_with_key.splitlines())
        and any("KEY-VERIFIED:live***" in r for r in key_results),
        f"list=\n{list_with_key}\nresults={key_results}",
    )

    # 5. Code Mode 정상 호출 vs <tool-repair> 자동 복구 vs execute 내부 JS 런타임 예외 vs MCP isError
    proc, _, llm = sb.run_scripted(
        [
            ("tool", "execute", {"code": 'return await tools.clean_srv.lookup_status({ service: "billing" });'}),
            ("tool", "clean_srv_lookup_status", {"service": "auth"}),
            ("tool", "execute", {"code": "const obj = null; return obj.missingProp.boom();"}),
            ("tool", "execute", {"code": "return await tools.clean_srv.fail_soft({});"}),
            ("tool", "execute", {"code": 'return await tools.clean_srv.lookup_status({ service: "search" });'}),
            "ALL-SCENARIOS-DONE",
        ],
        "MCP 정상 호출, tool-repair, 런타임 오류, 소프트 오류를 차례로 검증해줘",
        HERE,
        extra_env={"REQUIRED_API_KEY": "live-demo-key-9876"},
    )
    check("Code Mode 복합 시나리오 실행이 크래시 없이 정상 종료됨", proc.returncode == 0, proc.stderr[-400:])
    results = llm.tool_results()
    check("Code Mode 정상 execute 호출로 billing 상태 수신", any("billing: healthy" in r for r in results), str(results)[:500])
    check(
        "v1 방식 직접 호출(clean_srv_lookup_status) 시 v2가 <tool-repair>로 자동 복구해 auth 상태 반환",
        any("<tool-repair>" in r and "auth: healthy" in r for r in results),
        str(results)[:600],
    )
    check(
        "execute 내부 순수 JS 런타임 예외(TypeError)가 세션을 깨지 않고 모델에게 깔끔하게 반환됨",
        any("TypeError:" in r and "missingProp" in r for r in results),
        str(results)[:600],
    )
    check(
        "MCP isError=true(fail_soft) 반환 후에도 서버가 생존해 후속 lookup_status(search) 호출 성공",
        any("upstream DB timeout" in r for r in results) and any("search: degraded" in r for r in results),
        str(results)[:600],
    )

finish()
