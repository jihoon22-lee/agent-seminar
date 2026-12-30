"""PI-17 검증: Project Trust 경계 매트릭스 (--no-approve vs --approve vs defaultProjectTrust + 전역 보안 가드)."""
import json
import pathlib
import shutil
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import PiSandbox, _parse_jsonl, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
SECRET_VAL = "TRUST-TEST-SECRET-9911"


def sys_and_user_text(llm) -> tuple[str, str]:
    reqs = llm.main_requests()
    if not reqs:
        return "", ""
    sys_parts: list[str] = []
    user_parts: list[str] = []
    for msg in reqs[0].get("messages", []):
        role = msg.get("role")
        txt = llm.message_text(msg)
        if role in ("system", "developer"):
            sys_parts.append(txt)
        elif role == "user":
            user_parts.append(txt)
    return "\n".join(sys_parts), "\n".join(user_parts)


with PiSandbox("pi-17") as sb:
    # 전역 보안 가드 설치 (<agent-dir>/extensions/)
    global_ext_dir = sb.agent_dir / "extensions"
    global_ext_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(HERE / "global-guard" / "global-security-guard.ts", global_ext_dir / "global-security-guard.ts")

    # 테스트용 임시 .env는 저장소가 아닌 sb.root 내부에만 생성
    tmp_env = sb.root / ".env"
    tmp_env.write_text(f"API_SECRET={SECRET_VAL}\n", encoding="utf-8")

    # =========================================================================
    # A. --no-approve (비승인 상태) 경계 검증
    # =========================================================================
    proc_no, _, llm_no = sb.run_scripted(
        [
            ("tool", "read", {"path": str(tmp_env)}),
            ("tool", "bash", {"command": 'echo "PREFIX=${PI_TRUST_PREFIX:-none}"'}),
            "UNTRUSTED-DONE",
        ],
        "/audit checkout",
        HERE,
        approve=False,
    )
    check("1) --no-approve 실행 정상 종료", proc_no.returncode == 0, proc_no.stderr[-400:])

    tools_no = llm_no.tool_names(llm_no.main_requests()[0]) if llm_no.main_requests() else []
    sys_no, user_no = sys_and_user_text(llm_no)
    results_no = "\n".join(llm_no.tool_results())

    check(
        "2) [--no-approve] .pi/settings.json 차단: defaultTools(+grep) 미적용 & shellCommandPrefix 미실행",
        tools_no == ["bash", "edit", "read", "write"] and "PREFIX=none" in results_no,
        f"tools={tools_no} results={results_no[:300]}",
    )
    check(
        "3) [--no-approve] .pi/extensions & .pi/mcp.json 차단: project_probe·mcp__proj__project_ping·마커 미노출",
        "project_probe" not in tools_no
        and "mcp__proj__project_ping" not in tools_no
        and "[PROJECT-EXT-LOADED]" not in sys_no,
        f"tools={tools_no}",
    )
    check(
        "4) [--no-approve] .pi/skills·.pi/APPEND_SYSTEM.md·.pi/prompts 차단: 스킬/추가프롬프트 숨김 및 /audit 미확장",
        "project-deploy" not in sys_no
        and "[PROJECT-APPEND-TRUST-ONLY]" not in sys_no
        and "[PROJECT-PROMPT-EXPANDED]" not in user_no
        and "/audit checkout" in user_no,
        f"user={user_no[:200]}",
    )
    check(
        "5) [--no-approve] 전역 보안 가드는 여전히 활성: [GLOBAL-GUARD-ACTIVE] 주입 및 .env 읽기 차단(시크릿 비유출)",
        "[GLOBAL-GUARD-ACTIVE]" in sys_no
        and "[global-guard] .env 파일 접근 차단" in results_no
        and SECRET_VAL not in llm_no.all_text(),
        f"results={results_no[:300]}",
    )
    check(
        "6) [--no-approve] 보안 주의점: AGENTS.md 컨텍스트 파일은 Project Trust로 차단되지 않고 여전히 로드됨",
        "[AGENTS-UNTRUSTED-STILL-LOADS]" in sys_no,
        sys_no[-400:],
    )

    # --no-approve + --no-context-files 조합으로 AGENTS.md까지 차단 확인
    _, _, llm_noc = sb.run_scripted(["OK"], "hello", HERE, approve=False, extra_args=["--no-context-files"])
    sys_noc, _ = sys_and_user_text(llm_noc)
    check(
        "7) [--no-approve --no-context-files] 조합 시 AGENTS.md까지 완전 차단(전역 가드는 유지)",
        "[AGENTS-UNTRUSTED-STILL-LOADS]" not in sys_noc and "[GLOBAL-GUARD-ACTIVE]" in sys_noc,
        sys_noc[-400:],
    )

    # =========================================================================
    # B. --approve (승인 상태) 전체 리소스 로드 검증
    # =========================================================================
    proc_yes, _, llm_yes = sb.run_scripted(
        [
            ("tool", "bash", {"command": 'echo "PREFIX=${PI_TRUST_PREFIX:-none}"'}),
            ("tool", "project_probe", {}),
            ("tool", "mcp__proj__project_ping", {}),
            ("tool", "read", {"path": str(tmp_env)}),
            "TRUSTED-DONE",
        ],
        "/audit release-v2",
        HERE,
        approve=True,
    )
    check("8) --approve 실행 정상 종료", proc_yes.returncode == 0, proc_yes.stderr[-400:])

    tools_yes = llm_yes.tool_names(llm_yes.main_requests()[0]) if llm_yes.main_requests() else []
    sys_yes, user_yes = sys_and_user_text(llm_yes)
    results_yes = "\n".join(llm_yes.tool_results())

    check(
        "9) [--approve] .pi/settings.json·APPEND_SYSTEM.md·skills·prompts 로드: grep, prefix, 스킬, /audit 확장 확인",
        "grep" in tools_yes
        and "PREFIX=loaded-from-project" in results_yes
        and "[PROJECT-APPEND-TRUST-ONLY]" in sys_yes
        and "project-deploy" in sys_yes
        and "[PROJECT-PROMPT-EXPANDED] 대상: release-v2" in user_yes,
        f"tools={tools_yes} user={user_yes[:200]} res={results_yes[:300]}",
    )
    check(
        "10) [--approve] .pi/extensions & .pi/mcp.json 도구 실행 성공 + 전역 보안 가드 .env 차단 동시 유지",
        "project_probe" in tools_yes
        and "mcp__proj__project_ping" in tools_yes
        and "[PROJECT-EXT-LOADED]" in sys_yes
        and "PROJECT-PROBE-OK" in results_yes
        and "PROJECT-MCP-PONG" in results_yes
        and "[global-guard] .env 파일 접근 차단" in results_yes
        and SECRET_VAL not in llm_yes.all_text(),
        f"tools={tools_yes} res={results_yes[:400]}",
    )

    # =========================================================================
    # C. 비대화형 모드에서 --approve/--no-approve 생략 시 defaultProjectTrust 동작
    # =========================================================================
    # 프로젝트 .pi/settings.json에 "defaultProjectTrust": "always"를 넣어 두었으나
    # 전역 전용 설정이므로 자가 승인(self-approve)이 불가능해야 함!
    with FakeLLM(script=["DEFAULT-ASK-OK"]) as llm_def:
        sb.write_models(llm_def.pi_models_json())
        p_def = sb.pi(
            [
                "--agent-dir", str(sb.agent_dir),
                "--no-session", "--offline", "-p", "--mode", "json", "--model", "fake/echo",
                "hi",
            ],
            HERE,
        )
        tools_def = llm_def.tool_names(llm_def.main_requests()[0]) if llm_def.main_requests() else []
        sys_def, _ = sys_and_user_text(llm_def)

    # 이제 전역 settings.json에서 defaultProjectTrust: "always" 설정 시 자동 승인 확인
    sb.write_settings({"defaultProjectTrust": "always"})
    with FakeLLM(script=["GLOBAL-ALWAYS-OK"]) as llm_alw:
        sb.write_models(llm_alw.pi_models_json())
        p_alw = sb.pi(
            [
                "--agent-dir", str(sb.agent_dir),
                "--no-session", "--offline", "-p", "--mode", "json", "--model", "fake/echo",
                "hi",
            ],
            HERE,
        )
        tools_alw = llm_alw.tool_names(llm_alw.main_requests()[0]) if llm_alw.main_requests() else []
        sys_alw, _ = sys_and_user_text(llm_alw)

    check(
        "11) 프로젝트 .pi/settings.json의 defaultProjectTrust:'always'는 무시(자가 승인 불가), 전역 설정 시에만 자동 승인됨",
        p_def.returncode == 0
        and p_alw.returncode == 0
        and "project_probe" not in tools_def
        and "[PROJECT-EXT-LOADED]" not in sys_def
        and "project_probe" in tools_alw
        and "[PROJECT-EXT-LOADED]" in sys_alw,
        f"def_tools={tools_def} alw_tools={tools_alw}",
    )

finish()
