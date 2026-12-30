"""OMP-25 검증: 내장 pi.typebox/pi.zod 스키마, 커스텀 도구/명령/플래그,
세션 도중 setActiveTools 전환, appendEntry + sessionManager.getBranch() 복원 확인."""
import sys

sys.dont_write_bytecode = True

import json
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import FakeLLM, OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def read_jsonl(path: pathlib.Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def tool_schema(request: dict, name: str) -> dict | None:
    for tool in request.get("tools", []):
        fn = tool.get("function", {})
        if fn.get("name") == name:
            return fn.get("parameters")
    return None


with OmpSandbox("omp-25") as sb:
    sessions_dir = sb.root / "sessions"
    sessions_dir.mkdir()
    phase_log = sb.root / "phase-events.jsonl"
    base_flags = [
        "-p",
        "--mode", "json",
        "--no-lsp",
        "--no-title",
        "--no-judge",
        "--no-spotlight",
        "--offline",
        "--model", "fake/echo",
    ]
    env = {"OMP_PHASE_LOG": str(phase_log)}

    # ── Run 1: 신규 세션 (기본 research -> 세션 도중 implement 전환) ─────────
    with FakeLLM(
        script=[
            ("tool", "spec_inspect", {"target": "payment-ledger", "depth": 2}),
            (
                "tool",
                "phase_transition",
                {
                    "phase": "implement",
                    "reason": "architecture spec verified",
                    "ticket": "OMP-25",
                    "notes": ["enable write and edit"],
                },
            ),
            "IMPLEMENT-READY",
        ]
    ) as llm1:
        sb.write_models(llm1.omp_models_yml())
        proc1 = sb.omp(
            [*base_flags, "--session-dir", str(sessions_dir), "--workflow-phase", "research", "설계 점검 후 구현 전환"],
            HERE,
            extra_env=env,
        )
        reqs1 = llm1.main_requests()
        check("Run 1(신규 세션, --workflow-phase research) 정상 종료", proc1.returncode == 0, proc1.stderr[-500:])
        check("Run 1에서 3회 LLM 요청 발생(inspect -> transition -> final)", len(reqs1) == 3, f"got {len(reqs1)}")

        tb_schema = tool_schema(reqs1[0], "spec_inspect") or {}
        zod_schema = tool_schema(reqs1[0], "phase_transition") or {}
        check(
            "pi.typebox 도구(spec_inspect) JSON Schema가 node_modules 없이 정상 생성됨",
            tb_schema.get("type") == "object"
            and "target" in (tb_schema.get("required") or [])
            and (tb_schema.get("properties") or {}).get("depth", {}).get("type") == "number",
            json.dumps(tb_schema),
        )
        check(
            "pi.zod 도구(phase_transition) JSON Schema(z.enum 포함)가 정상 생성됨",
            zod_schema.get("type") == "object"
            and (zod_schema.get("properties") or {}).get("phase", {}).get("enum") == ["research", "implement"]
            and set(zod_schema.get("required") or []) >= {"phase", "reason", "ticket"},
            json.dumps(zod_schema),
        )

        tools_r0 = llm1.tool_names(reqs1[0])
        tools_r1 = llm1.tool_names(reqs1[1])
        tools_r2 = llm1.tool_names(reqs1[2])
        check(
            "research 단계(REQ 0/1)에서는 read·커스텀 도구만 노출되고 write·edit·bash는 비활성",
            "read" in tools_r0
            and "spec_inspect" in tools_r0
            and "phase_transition" in tools_r0
            and not ({"write", "edit", "bash"} & set(tools_r0))
            and not ({"write", "edit", "bash"} & set(tools_r1)),
            f"r0={tools_r0}, r1={tools_r1}",
        )
        check(
            "phase_transition 호출 직후 REQ 2에서 setActiveTools가 write·edit·bash를 실시간 활성화함",
            {"write", "edit", "bash"}.issubset(set(tools_r2)),
            f"r2={tools_r2}",
        )

        results1 = llm1.tool_results()
        inspect1 = json.loads(results1[0]) if results1 else {}
        check(
            "spec_inspect가 getFlag('workflow-phase'), getAllTools > getActiveTools, registerCommand('phase')를 보고함",
            inspect1.get("flagValue") == "research"
            and inspect1.get("allToolsCount", 0) > len(inspect1.get("activeTools", []))
            and inspect1.get("hasPhaseCommand") is True
            and inspect1.get("savedTransitions") == 0,
            str(inspect1),
        )

    session_files = sorted(sessions_dir.rglob("*.jsonl"))
    check("세션 JSONL 파일이 샌드박스 sessions_dir에 저장됨", len(session_files) == 1, str(session_files))
    session_file = session_files[0]

    # ── Run 2: --continue로 세션 재개 -> branch 기록에서 implement 자동 복원 ─
    with FakeLLM(
        script=[
            ("tool", "spec_inspect", {"target": "after-continue", "includeHistory": True}),
            "CONTINUE-OK",
        ]
    ) as llm2:
        sb.write_models(llm2.omp_models_yml())
        proc2 = sb.omp(
            [*base_flags, "--session-dir", str(sessions_dir), "--continue", "이전 구현 단계 이어서 진행"],
            HERE,
            extra_env=env,
        )
        reqs2 = llm2.main_requests()
        tools_c0 = llm2.tool_names(reqs2[0]) if reqs2 else []
        res2 = llm2.tool_results()
        inspect2 = json.loads(res2[-1]) if res2 else {}
        check(
            "Run 2(--continue)에서 sessionManager.getBranch()가 implement 단계를 복원해 REQ 0부터 write·edit 활성",
            proc2.returncode == 0
            and {"write", "edit", "bash"}.issubset(set(tools_c0))
            and inspect2.get("currentPhase") == "implement"
            and inspect2.get("savedTransitions") == 1
            and inspect2.get("history", [{}])[-1].get("ticket") == "OMP-25",
            f"rc={proc2.returncode}, tools={tools_c0}, inspect={inspect2}",
        )

    # ── Run 3: /phase research 슬래시 명령 직접 실행(LLM 0회) -> --session 재개 ─
    with FakeLLM(script=["SHOULD-NOT-BE-CALLED"]) as llm_cmd:
        sb.write_models(llm_cmd.omp_models_yml())
        proc_cmd = sb.omp(
            [*base_flags, "--session", str(session_file), "/phase research"],
            HERE,
            extra_env=env,
        )
        check(
            "pi.registerCommand('/phase research')가 LLM 호출 없이 직접 실행되어 세션 브랜치에 기록됨",
            proc_cmd.returncode == 0
            and len(llm_cmd.main_requests()) == 0
            and '"source":"command"' in session_file.read_text(encoding="utf-8"),
            f"rc={proc_cmd.returncode}, llm_reqs={len(llm_cmd.main_requests())}, stderr={proc_cmd.stderr[-300:]}",
        )

    with FakeLLM(script=["BACK-TO-RESEARCH"]) as llm3:
        sb.write_models(llm3.omp_models_yml())
        proc3 = sb.omp(
            [*base_flags, "--session", str(session_file), "현재 도구 상태 확인"],
            HERE,
            extra_env=env,
        )
        reqs3 = llm3.main_requests()
        tools_s0 = llm3.tool_names(reqs3[0]) if reqs3 else []
        check(
            "Run 3(--session <path>)에서 /phase research 기록이 복원되어 write·edit·bash가 다시 잠김",
            proc3.returncode == 0 and not ({"write", "edit", "bash"} & set(tools_s0)),
            f"rc={proc3.returncode}, tools={tools_s0}",
        )

    # ── Run 4: 신규 임시 세션에 CLI 플래그 --workflow-phase implement 직접 전달 ─
    with FakeLLM(script=["DIRECT-IMPLEMENT"]) as llm4:
        sb.write_models(llm4.omp_models_yml())
        proc4 = sb.omp(
            [*base_flags, "--no-session", "--workflow-phase", "implement", "즉시 구현 모드 시작"],
            HERE,
            extra_env=env,
        )
        reqs4 = llm4.main_requests()
        tools_f0 = llm4.tool_names(reqs4[0]) if reqs4 else []
        check(
            "Run 4(--no-session --workflow-phase implement)에서 pi.getFlag()로 초기부터 write·edit·bash 활성",
            proc4.returncode == 0 and {"write", "edit", "bash"}.issubset(set(tools_f0)),
            f"rc={proc4.returncode}, tools={tools_f0}",
        )

finish()
