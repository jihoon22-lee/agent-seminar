"""OMP-29 검증: OmpRpcClient로 live `omp --mode rpc` 프로세스 양방향 제어
(ready 핸드셰이크, available_commands_update, id 상관 get_state/bash/excludeFromContext/
prompt/get_messages/new_session, EOF 정상 종료, --no-ui 헤드리스 확장 모드)."""
import sys

sys.dont_write_bytecode = True

import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / "tools"))

from harness_test import FakeLLM, OmpSandbox, check, finish  # noqa: E402
from rpc_client import OmpRpcClient  # noqa: E402


def build_rpc_cmd(sb: OmpSandbox, *, no_ui: bool = False) -> list[str]:
    return [
        sb.bin,
        "--mode", "rpc",
        *(["--no-ui"] if no_ui else []),
        "--no-session",
        "--no-lsp",
        "--no-title",
        "--no-judge",
        "--no-spotlight",
        "--offline",
        "--model", "fake/echo",
    ]


def read_jsonl(path: pathlib.Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


with OmpSandbox("omp-29") as sb:
    # ── Session 1: 기본 `--mode rpc` 전체 프로토콜 수명주기 ──────────────────
    ext_log_ui = sb.root / "ext-rpc-ui.jsonl"
    with FakeLLM(
        script=[
            ("tool", "read", {"path": "service.yaml"}),
            "RPC-MULTITURN-COMPLETE",
        ]
    ) as llm:
        sb.write_models(llm.omp_models_yml())
        client = OmpRpcClient(
            build_rpc_cmd(sb, no_ui=False),
            HERE,
            dict(sb.env, OMP_RPC_EXT_LOG=str(ext_log_ui)),
        )
        try:
            # 1. ready 핸드셰이크 & available_commands_update
            ready, cmds_frame = client.wait_startup()
            check(
                "startup `ready` 핸드셰이크가 protocolVersion=1, supported=[1,2], supportsBashExcludeFromContext=true 반환",
                isinstance(ready, dict)
                and ready.get("protocolVersion") == 1
                and 2 in (ready.get("supportedProtocolVersions") or [])
                and ready.get("supportsBashExcludeFromContext") is True
                and int(ready.get("maxFrameBytes") or 0) > 0,
                f"ready={ready}, stderr={client.stderr_text[:300]}",
            )
            cmd_names = [c.get("name") for c in (cmds_frame or {}).get("commands", [])]
            check(
                "`available_commands_update` 프레임이 수신되고 확장 등록 명령(rpc-status)을 포함함",
                isinstance(cmds_frame, dict) and len(cmd_names) > 0 and "rpc-status" in cmd_names,
                f"cmd_count={len(cmd_names)}, has_rpc_status={'rpc-status' in cmd_names}",
            )

            # 2. id 상관 get_state
            st1, _ = client.request("get_state", req_id="req-state-1")
            st1_data = (st1 or {}).get("data") or {}
            initial_sid = st1_data.get("sessionId")
            check(
                "id 상관 `get_state`가 fake/echo 모델·sessionId·messageCount=0·isSettled=true를 반환함",
                (st1 or {}).get("success") is True
                and (st1 or {}).get("id") == "req-state-1"
                and (st1_data.get("model") or {}).get("id") == "echo"
                and isinstance(initial_sid, str) and len(initial_sid) > 8
                and st1_data.get("messageCount") == 0
                and st1_data.get("isSettled") is True,
                str(st1)[:400],
            )

            # 3. 직접 `bash` (기본: 다음 prompt 컨텍스트에 포함)
            b_inc, _ = client.request("bash", req_id="req-bash-inc", command="echo OMP_RPC_INCLUDED_29")
            b_inc_data = (b_inc or {}).get("data") or {}
            check(
                "RPC `bash`(기본)가 exitCode=0으로 실행되고 OMP_RPC_INCLUDED_29 출력을 반환함",
                (b_inc or {}).get("success") is True
                and b_inc_data.get("exitCode") == 0
                and "OMP_RPC_INCLUDED_29" in str(b_inc_data.get("output") or ""),
                str(b_inc)[:300],
            )

            # 4. 직접 `bash` + excludeFromContext=true (컨텍스트 제외)
            b_exc, _ = client.request(
                "bash",
                req_id="req-bash-exc",
                command="echo OMP_RPC_EXCLUDED_29",
                excludeFromContext=True,
            )
            b_exc_data = (b_exc or {}).get("data") or {}
            check(
                "RPC `bash`(excludeFromContext=true)가 정상 실행되고 OMP_RPC_EXCLUDED_29를 반환함",
                (b_exc or {}).get("success") is True
                and b_exc_data.get("exitCode") == 0
                and "OMP_RPC_EXCLUDED_29" in str(b_exc_data.get("output") or ""),
                str(b_exc)[:300],
            )

            # 5. 멀티턴 `prompt` (FakeLLM -> read service.yaml -> 최종 응답 -> session_settled)
            p_resp, run_events, settled = client.prompt_and_wait(
                "service.yaml을 읽고 요약해줘",
                req_id="req-prompt-1",
            )
            event_types = [e.get("type") for e in run_events]
            check(
                "멀티턴 `prompt`가 id 상관 응답과 전체 이벤트 수명주기(tool_execution_start/end -> prompt_result -> session_settled) 완주",
                (p_resp or {}).get("success") is True
                and (p_resp or {}).get("id") == "req-prompt-1"
                and settled is not None
                and {"agent_start", "turn_start", "tool_execution_start", "tool_execution_end", "agent_end", "prompt_result", "session_settled"}.issubset(set(event_types)),
                f"resp={p_resp}, types={event_types}",
            )

            all_llm_text = llm.all_text()
            check(
                "excludeFromContext 경계 검증: 모델은 OMP_RPC_INCLUDED_29와 service.yaml만 보고 OMP_RPC_EXCLUDED_29는 보지 못함",
                "OMP_RPC_INCLUDED_29" in all_llm_text
                and "payment-api" in all_llm_text
                and "OMP_RPC_EXCLUDED_29" not in all_llm_text,
                all_llm_text[:500],
            )

            # 6. `get_messages` 누적 메시지 검증
            m_resp, _ = client.request("get_messages", req_id="req-msgs-1")
            msgs = ((m_resp or {}).get("data") or {}).get("messages") or []
            roles = [m.get("role") for m in msgs]
            check(
                "`get_messages`가 bashExecution(2)·user·assistant·toolResult·assistant 전체 히스토리를 반환함",
                (m_resp or {}).get("success") is True
                and roles.count("bashExecution") == 2
                and "user" in roles
                and "toolResult" in roles
                and roles.count("assistant") >= 2,
                f"roles={roles}",
            )

            # 7. `new_session` 세션 초기화 + 새 sessionId + messageCount=0
            ns_resp, _ = client.request("new_session", req_id="req-new-1")
            st2, _ = client.request("get_state", req_id="req-state-2")
            st2_data = (st2 or {}).get("data") or {}
            new_sid = st2_data.get("sessionId")
            check(
                "`new_session`이 프로세스 재시작 없이 세션을 초기화함(cancelled=false, 새 sessionId, messageCount=0)",
                (ns_resp or {}).get("success") is True
                and ((ns_resp or {}).get("data") or {}).get("cancelled") is False
                and isinstance(new_sid, str) and new_sid != initial_sid
                and st2_data.get("messageCount") == 0,
                f"ns={ns_resp}, old_sid={initial_sid}, new_sid={new_sid}, msgCount={st2_data.get('messageCount')}",
            )
        finally:
            rc_ui = client.close()

        check("`omp --mode rpc`가 stdin EOF만으로 exit code 0 정상 종료함", rc_ui == 0, f"rc={rc_ui}, stderr={client.stderr_text[:300]}")

    # ── Session 2: `--mode rpc --no-ui` 헤드리스 확장 모드 비교 검증 ──────────
    ext_log_noui = sb.root / "ext-rpc-noui.jsonl"
    with FakeLLM(script=["NO-UI-OK"]) as llm2:
        sb.write_models(llm2.omp_models_yml())
        client2 = OmpRpcClient(
            build_rpc_cmd(sb, no_ui=True),
            HERE,
            dict(sb.env, OMP_RPC_EXT_LOG=str(ext_log_noui)),
        )
        try:
            ready2, cmds2 = client2.wait_startup()
            st_noui, _ = client2.request("get_state", req_id="req-noui-state")
        finally:
            rc_noui = client2.close()

        ui_records = read_jsonl(ext_log_ui)
        noui_records = read_jsonl(ext_log_noui)
        check(
            "`--mode rpc`는 hasUI=true, `--mode rpc --no-ui`는 hasUI=false 헤드리스 확장 모드로 동작하고 정상 종료함",
            isinstance(ready2, dict)
            and isinstance(cmds2, dict)
            and (st_noui or {}).get("success") is True
            and rc_noui == 0
            and len(ui_records) >= 1 and ui_records[0].get("mode") == "rpc" and ui_records[0].get("hasUI") is True
            and len(noui_records) >= 1 and noui_records[0].get("mode") == "rpc" and noui_records[0].get("hasUI") is False,
            f"ui={ui_records}, noui={noui_records}, rc_noui={rc_noui}",
        )

finish()
