"""V2-24 검증: MCP resources/prompts, codemode:false(Direct) vs Code Mode, disabled:true vs enabled:false 함정, per-tool permissions deny 확인."""
import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def rpc_smoke(calls: list[dict]) -> list[dict]:
    payload = "\n".join(json.dumps(c, ensure_ascii=False) for c in calls) + "\n"
    proc = subprocess.run(
        [sys.executable, str(HERE / "server.py")],
        input=payload,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip().startswith("{")]


# 1. Direct stdio protocol check of server.py capabilities
smoke = {
    r["id"]: r.get("result")
    for r in rpc_smoke([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}},
        {"jsonrpc": "2.0", "id": 2, "method": "resources/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "resources/read", "params": {"uri": "runbook://payment/restart"}},
        {"jsonrpc": "2.0", "id": 4, "method": "prompts/list"},
        {"jsonrpc": "2.0", "id": 5, "method": "prompts/get", "params": {"name": "incident-report", "arguments": {"ticket_id": "INC-1"}}},
    ])
    if "id" in r
}
check(
    "server.py가 tools·resources·prompts 3개 capabilities와 런북 3종·프롬프트 2종을 정상 응답",
    set((smoke.get(1) or {}).get("capabilities", {}).keys()) == {"tools", "resources", "prompts"}
    and len((smoke.get(2) or {}).get("resources", [])) == 3
    and "[RUNBOOK:PAYMENT-RESTART-DRAIN-30S]" in str(smoke.get(3))
    and len((smoke.get(4) or {}).get("prompts", [])) == 2
    and "[INCIDENT-REPORT:INC-1]" in str(smoke.get(5)),
    str(smoke)[:500],
)

with OpenCodeV2Sandbox("v2-24") as sb:
    # ------------------------------------------------------------------
    # 2. Main v2.6.7 run: Code Mode + Direct Mode + disabled:true + resources + prompts + deny
    # ------------------------------------------------------------------
    trace_rb = sb.root / "trace-runbooks.jsonl"
    trace_dir = sb.root / "trace-direct.jsonl"
    trace_off = sb.root / "trace-legacy-off.jsonl"
    inspect_file = sb.root / "mcp-inspect.json"

    overlay_traces = {
        "model": "fake/echo",
        "mcp": {
            "servers": {
                "runbooks": {"type": "local", "command": ["python3", "server.py"], "environment": {"MCP_TRACE_FILE": str(trace_rb)}},
                "ops_direct": {"type": "local", "command": ["python3", "server.py"], "codemode": False, "environment": {"MCP_TRACE_FILE": str(trace_dir)}},
                "legacy_off": {"type": "local", "command": ["python3", "server.py"], "disabled": True, "environment": {"MCP_TRACE_FILE": str(trace_off)}},
            }
        }
    }

    proc, events, llm = sb.run_scripted(
        [
            # (a) Direct Mode 허용 도구 호출 & 차단 도구 호출
            ("tool", "ops_direct_service_status", {"service": "payment"}),
            ("tool", "ops_direct_danger_purge", {"service": "payment"}),
            # (b) Code Mode 허용 도구 & search & 차단 도구 호출
            ("tool", "execute", {"code": 'return await tools.runbooks.service_status({ service: "auth" });'}),
            ("tool", "execute", {"code": 'return await search({ namespace: "runbooks" });'}),
            ("tool", "execute", {"code": 'return await tools.runbooks.danger_purge({ service: "auth" });'}),
            # (c) v2 Code Mode의 tools.opencode.*로 MCP resources 목록/템플릿 조회 및 본문 읽기
            ("tool", "execute", {"code": 'return await tools.opencode.list_mcp_resources({ server: "runbooks" });'}),
            ("tool", "execute", {"code": 'return await tools.opencode.read_mcp_resource({ server: "runbooks", uri: "runbook://payment/restart" });'}),
            "MAIN-DONE",
            "PROMPT-SESSION-DONE",
        ],
        "MCP 리소스·프롬프트·Direct Mode를 점검해줘",
        HERE,
        extra_env={
            "OPENCODE_CONFIG_CONTENT": json.dumps(overlay_traces),
            "MCP_INSPECT_FILE": str(inspect_file),
            "TRIGGER_PROMPT_CMD": "1",
        },
    )
    check("opencode v2 run 정상 종료", proc.returncode == 0, proc.stderr[-400:])

    reqs = llm.main_requests()
    model_tools = llm.tool_names(reqs[0]) if reqs else []
    check(
        "Direct Mode(codemode:false)는 ops_direct_service_status를 모델 도구 목록에 직접 노출하고, Code Mode(runbooks)는 execute 뒤에 숨김",
        "ops_direct_service_status" in model_tools
        and "execute" in model_tools
        and "runbooks_service_status" not in model_tools
        and "ops_direct_danger_purge" not in model_tools
        and not any(t.startswith("legacy_off_") for t in model_tools),
        str(model_tools),
    )

    results = llm.tool_results()
    check(
        "Direct Mode 허용 도구(ops_direct_service_status)는 실행되고, deny된 ops_direct_danger_purge는 차단됨",
        any('"payment"' in r and '"degraded"' in r for r in results)
        and any("No tool named" in r and "ops_direct_danger_purge" in r for r in results),
        str([r[:180] for r in results[:3]]),
    )

    rb_trace_lines = [json.loads(l) for l in trace_rb.read_text(encoding="utf-8").splitlines() if l.strip()] if trace_rb.exists() else []
    rb_called_tools = [m.get("params", {}).get("name") for m in rb_trace_lines if m.get("method") == "tools/call"]
    search_results = [r for r in results if '"tools.runbooks.service_status"' in r]
    check(
        "Code Mode 허용 도구(tools.runbooks.service_status)는 실행되고, deny된 danger_purge는 search 및 실행에서 모두 차단되며 서버에 전달되지 않음",
        any('"auth"' in r and '"healthy"' in r for r in results)
        and bool(search_results)
        and all("danger_purge" not in s for s in search_results)
        and any("Unknown tool 'runbooks.danger_purge'" in r for r in results)
        and "danger_purge" not in rb_called_tools,
        f"called={rb_called_tools} res={results[2:5]}",
    )

    check(
        "MCP resources: tools.opencode.list_mcp_resources가 런북 3종 + URI 템플릿을 반환하고 read_mcp_resource가 본문을 읽음",
        any("runbook://payment/restart" in r and "runbook://{service}/restart" in r for r in results)
        and any("[RUNBOOK:PAYMENT-RESTART-DRAIN-30S]" in r for r in results)
        and any(m.get("method") == "resources/list" for m in rb_trace_lines)
        and any(m.get("method") == "resources/read" for m in rb_trace_lines),
        str([r[:200] for r in results[5:7]]),
    )

    # Check disabled:true + ctx.mcp.list() + ctx.command.list()
    inspected = json.loads(inspect_file.read_text(encoding="utf-8")) if inspect_file.exists() else {}
    mcp_status = {item["name"]: item.get("status", {}).get("status") for item in inspected.get("mcp", [])}
    cmd_names = {c["name"] for c in inspected.get("commands", [])}
    check(
        "disabled:true인 legacy_off는 프로세스가 기동되지 않고 ctx.mcp.list()에 disabled로 표시되며 명령 목록에서도 제외됨",
        not trace_off.exists()
        and mcp_status.get("legacy_off") == "disabled"
        and mcp_status.get("runbooks") == "connected"
        and mcp_status.get("ops_direct") == "connected"
        and "legacy_off:incident-report" not in cmd_names,
        f"spawned={trace_off.exists()} status={mcp_status} cmds={sorted(cmd_names)}",
    )

    check(
        "MCP prompts가 ctx.command.list()에 <server>:<prompt> 형식으로 등록됨 (runbooks:incident-report, runbooks:review-checklist)",
        {"runbooks:incident-report", "runbooks:review-checklist"} <= cmd_names,
        str(sorted(cmd_names)),
    )

    # Verify prompts/get received REAL ticket_id="INC-4242" (NOT v1's literal "$1"!) and expanded into LLM user message
    prompts_get_calls = [m for m in rb_trace_lines if m.get("method") == "prompts/get"]
    all_user_msgs = [
        llm.message_text(m)
        for req in llm.main_requests()
        for m in req.get("messages", [])
        if m.get("role") == "user"
    ]
    check(
        "v2 개선 확인: ctx.session.command 실행 시 prompts/get에 리터럴 '$1'이 아닌 실제 인자(ticket_id='INC-4242')가 전달되고 본문이 모델에 주입됨",
        inspected.get("promptCommand", {}).get("ok") is True
        and any((c.get("params", {}).get("arguments") or {}).get("ticket_id") == "INC-4242" for c in prompts_get_calls)
        and any("[INCIDENT-REPORT:INC-4242]" in u for u in all_user_msgs),
        f"cmd={inspected.get('promptCommand')} prompts_get={prompts_get_calls} users={[u[:120] for u in all_user_msgs]}",
    )

    # ------------------------------------------------------------------
    # 3. Schema gotcha verification: v1-style `enabled: false` under v2 `mcp.servers` does NOT disable the server!
    # ------------------------------------------------------------------
    gotcha_inspect = sb.root / "gotcha-inspect.json"
    gotcha_overlay = {
        "mcp": {
            "servers": {
                "v1_flag_trap": {
                    "type": "local",
                    "command": ["python3", "server.py"],
                    "enabled": False,
                }
            }
        }
    }
    proc_g, _, _ = sb.run_scripted(
        [("tool", "execute", {"code": 'return await tools.runbooks.service_status({ service: "gateway" });'}), "OK"],
        "v1 enabled:false 함정 확인",
        HERE,
        extra_env={
            "OPENCODE_CONFIG_CONTENT": json.dumps(gotcha_overlay),
            "MCP_INSPECT_FILE": str(gotcha_inspect),
        },
    )
    gotcha_data = json.loads(gotcha_inspect.read_text(encoding="utf-8")) if gotcha_inspect.exists() else {}
    gotcha_status = {item["name"]: item.get("status", {}).get("status") for item in gotcha_data.get("mcp", [])}
    check(
        "v2 스키마 함정 확인: mcp.servers.<name>에 구버전 'enabled: false'를 쓰면 무시되어 connected로 기동됨 (반드시 disabled: true 사용)",
        proc_g.returncode == 0 and gotcha_status.get("v1_flag_trap") == "connected",
        str(gotcha_status),
    )

finish()
