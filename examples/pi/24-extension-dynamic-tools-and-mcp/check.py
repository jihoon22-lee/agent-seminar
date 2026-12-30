"""PI-24 검증: Extension 동적 도구 게이팅(setActiveTools/getActiveTools/getAllTools) + 런타임 MCP 핫스왑(register/unregister/getMcpServers) + 동적 프로바이더 등록(registerProvider)."""
from __future__ import annotations

import json
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import PiSandbox, _parse_jsonl, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with PiSandbox("pi-24") as sb:
    out_dir = sb.root / "release-out"

    # =========================================================================
    # 1. pi.registerProvider() 검증: models.json을 전혀 작성하지 않고
    #    PHASE_PROVIDER_URL만으로 `pi --list-models`에 phase-proxy/phase-echo가 나타나는지 확인!
    # =========================================================================
    with FakeLLM(script=[]) as probe_llm:
        list_proc = sb.pi(
            [
                "--agent-dir",
                str(sb.agent_dir),
                "--offline",
                "--approve",
                "--list-models",
                "phase-echo",
            ],
            HERE,
            extra_env={
                "PHASE_PROVIDER_URL": probe_llm.base_url,
                "PHASE_PYTHON": sys.executable,
            },
        )
        check(
            "pi.registerProvider(): models.json 없이도 --list-models에 phase-proxy / phase-echo가 등록됨",
            list_proc.returncode == 0
            and "phase-proxy" in list_proc.stdout
            and "phase-echo" in list_proc.stdout
            and not (sb.agent_dir / "models.json").exists(),
            f"rc={list_proc.returncode} out={list_proc.stdout} err={list_proc.stderr}",
        )

    # =========================================================================
    # 2~11. 실제 다중 턴 워크플로 검증 (models.json 없이 동적 등록한 phase-proxy/phase-echo로 직접 호출!)
    #   Turn 1 (research) : inspect_workflow -> read-only tools + research_kb 확인
    #   Turn 2 (research) : codemode -> tools.mcp__research_kb__get_spec({ topic: "auth-flow" }) 성공
    #   Turn 3 (transition): switch_phase({ phase: "execute" }) -> write/edit/bash/apply_release_note 활성 + MCP 핫스왑
    #   Turn 4 (execute)  : apply_release_note({ version: "1.2.0", note: "..." }) -> 신규 활성화 도구 호출 성공
    #   Turn 5 (execute)  : codemode -> exec_ops 성공 + 해제된 research_kb 호출 거부 확인!
    #   Turn 6 (execute)  : inspect_workflow -> 최종 상태 검증
    # =========================================================================
    cm_research_js = """
const specRes = await tools.mcp__research_kb__get_spec({ topic: "auth-flow" });
const specData = specRes.structuredContent ?? JSON.parse(specRes.content[0].text);
return {
  step: "research_mcp",
  owner: specData.spec.owner,
  guardrail_count: specData.spec.guardrails.length,
};
""".strip()

    cm_execute_js = """
// 1) 새로 동적 등록된 exec_ops MCP 서버 도구 호출 (연결 완료까지 자동 대기 후 실행)
const gateRes = await tools.mcp__exec_ops__check_release_gate({ version: "1.2.0" });
const gateData = gateRes.structuredContent ?? JSON.parse(gateRes.content[0].text);

// 2) unregisterMcpServer("research_kb")로 해제된 이전 서버 호출은 실패해야 함
let unregisteredErr = null;
try {
  await tools.mcp__research_kb__get_spec({ topic: "auth-flow" });
} catch (err) {
  unregisteredErr = String(err.message || err);
}

return {
  step: "execute_mcp",
  gate_passed: gateData.gate_passed,
  gate_version: gateData.version,
  unregistered_research_err: unregisteredErr,
};
""".strip()

    script = [
        ("tool", "inspect_workflow", {}),
        ("tool", "codemode", {"code": cm_research_js}),
        ("tool", "switch_phase", {"phase": "execute", "reason": "auth-flow spec verified, ready to release"}),
        ("tool", "apply_release_note", {"version": "1.2.0", "note": "OAuth2 PKCE timeout guard added"}),
        ("tool", "codemode", {"code": cm_execute_js}),
        ("tool", "inspect_workflow", {}),
        "PHASE-WORKFLOW-DONE",
    ]

    with FakeLLM(script=script) as llm:
        # 의도적으로 sb.write_models()를 호출하지 않음 → 전적으로 extension의 pi.registerProvider()에 의존!
        proc = sb.pi(
            [
                "--agent-dir",
                str(sb.agent_dir),
                "--no-session",
                "--offline",
                "--approve",
                "-p",
                "--mode",
                "json",
                "--model",
                "phase-proxy/phase-echo",
                "research 단계에서 스펙을 확인한 뒤 execute 단계로 전환해 릴리스 노트와 게이트 검증을 완료해줘.",
            ],
            HERE,
            extra_env={
                "PHASE_PROVIDER_URL": llm.base_url,
                "PHASE_OUTPUT_DIR": str(out_dir),
                "PHASE_PYTHON": sys.executable,
            },
        )
        events = _parse_jsonl(proc.stdout)

        check(
            "동적 등록 프로바이더(phase-proxy/phase-echo)로 다중 턴 워크플로 세션 정상 종료",
            proc.returncode == 0 and not (sb.agent_dir / "models.json").exists(),
            f"rc={proc.returncode} stderr={proc.stderr[-500:]}",
        )

        reqs = llm.main_requests()
        check(
            "FakeLLM이 동적 프로바이더 phase-proxy의 phase-echo 모델로 7회 요청을 정상 수신함",
            len(reqs) >= 7 and all(r.get("model") == "phase-echo" for r in reqs),
            f"req_count={len(reqs)} models={[r.get('model') for r in reqs]}",
        )

        # Turn 1 (research) LLM tools 배열 검사
        tools_turn1 = llm.tool_names(reqs[0]) if reqs else []
        check(
            "research 단계(Turn 1) LLM tools 배열: 읽기 전용 도구+switch_phase+codemode만 포함, write/edit/bash/apply_release_note 제외",
            {"read", "grep", "find", "ls", "codemode", "switch_phase", "inspect_workflow"}.issubset(tools_turn1)
            and "write" not in tools_turn1
            and "edit" not in tools_turn1
            and "bash" not in tools_turn1
            and "apply_release_note" not in tools_turn1,
            f"turn1_tools={tools_turn1}",
        )

        # Turn 4 (switch_phase 실행 직후 LLM 요청 = reqs[3]) tools 배열이 실제로 바뀌었는지 검사!
        tools_after_switch = llm.tool_names(reqs[3]) if len(reqs) >= 4 else []
        check(
            "execute 전환 직후(Turn 4) LLM tools 배열이 실제 변경됨: write/edit/bash/apply_release_note 추가, grep/find/ls 제거",
            {"read", "edit", "write", "bash", "codemode", "switch_phase", "inspect_workflow", "apply_release_note"}.issubset(
                tools_after_switch
            )
            and "grep" not in tools_after_switch
            and "find" not in tools_after_switch
            and "ls" not in tools_after_switch,
            f"after_switch_tools={tools_after_switch}",
        )

        # 각 턴 도구 결과 JSON 파싱
        results = llm.tool_results()
        parsed_results: list[dict] = []
        for r in results:
            for line in r.splitlines():
                s = line.strip()
                if s.startswith("{") and s.endswith("}"):
                    try:
                        parsed_results.append(json.loads(s))
                    except json.JSONDecodeError:
                        pass

        inspect_items = [o for o in parsed_results if "allToolsCount" in o]
        inspect_before = inspect_items[0] if len(inspect_items) >= 1 else {}
        inspect_after = inspect_items[-1] if len(inspect_items) >= 2 else {}
        research_mcp_res = next((o for o in parsed_results if o.get("step") == "research_mcp"), {})
        switch_res = next((o for o in parsed_results if "beforeMcp" in o and "afterMcp" in o), {})
        release_res = next((o for o in parsed_results if o.get("applied") is True), {})
        exec_mcp_res = next((o for o in parsed_results if o.get("step") == "execute_mcp"), {})

        check(
            "research 단계 inspect_workflow: getAllTools()에는 defaultActive:false 도구가 존재하지만 activeTools·getMcpServers()는 research 전용",
            inspect_before.get("phase") == "research"
            and inspect_before.get("hasReleaseToolInAll") is True
            and inspect_before.get("releaseToolActive") is False
            and inspect_before.get("allToolsCount", 0) > len(inspect_before.get("activeTools", []))
            and inspect_before.get("mcpServers") == ["research_kb"],
            str(inspect_before),
        )

        check(
            "research 단계 동적 MCP(research_kb): codemode에서 get_spec('auth-flow') 조회 성공",
            research_mcp_res.get("owner") == "platform-security"
            and research_mcp_res.get("guardrail_count") == 3,
            str(research_mcp_res),
        )

        check(
            "switch_phase 실행 결과: getActiveTools() 전환 및 getMcpServers() 핫스왑(research_kb → exec_ops) 기록",
            switch_res.get("prevPhase") == "research"
            and switch_res.get("phase") == "execute"
            and switch_res.get("beforeMcp") == ["research_kb"]
            and switch_res.get("afterMcp") == ["exec_ops"]
            and "apply_release_note" not in switch_res.get("beforeActive", [])
            and "apply_release_note" in switch_res.get("afterActive", []),
            str(switch_res),
        )

        release_file = out_dir / "release-1.2.0.txt"
        check(
            "execute 단계에서 동적 활성화된 apply_release_note 도구 실행 및 sb.root 내 파일 생성 성공",
            release_res.get("applied") is True
            and release_res.get("version") == "1.2.0"
            and release_file.is_file()
            and "OAuth2 PKCE timeout guard added" in release_file.read_text(encoding="utf-8"),
            f"res={release_res} exists={release_file.is_file()}",
        )

        check(
            "execute 단계 동적 MCP 핫스왑 실증: 새 exec_ops(check_release_gate) 성공 & 해제된 research_kb 호출 거부",
            exec_mcp_res.get("gate_passed") is True
            and exec_mcp_res.get("gate_version") == "1.2.0"
            and bool(exec_mcp_res.get("unregistered_research_err")),
            str(exec_mcp_res),
        )

        check(
            "최종 inspect_workflow: phase=execute, releaseToolActive=true, mcpServers=['exec_ops'] 일관성 확인",
            inspect_after.get("phase") == "execute"
            and inspect_after.get("releaseToolActive") is True
            and inspect_after.get("mcpServers") == ["exec_ops"]
            and any(e.get("type") == "agent_end" for e in events),
            str(inspect_after),
        )

finish()
