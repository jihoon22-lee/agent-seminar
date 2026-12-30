"""PI-15 검증: 전역/프로젝트 settings.json 우선순위, shellCommandPrefix, defaultTools(+/- vs CLI), 시스템 프롬프트 조립 확인."""
import json
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def system_prompt_text(llm) -> str:
    reqs = llm.main_requests()
    if not reqs:
        return ""
    for msg in reqs[0].get("messages", []):
        if msg.get("role") in ("system", "developer"):
            return llm.message_text(msg)
    return json.dumps(reqs[0], ensure_ascii=False)


with PiSandbox(
    "pi-15",
    settings={
        "defaultTools": ["+grep", "-write"],
        "shellCommandPrefix": "export PI_SCOPE=global\nexport PI_GLOBAL_ONLY=from-global",
    },
) as sb:
    # 전역 AGENTS.md 및 전역 APPEND_SYSTEM.md 구성
    (sb.agent_dir / "AGENTS.md").write_text("[GLOBAL-AGENTS-PI15]\n전역 기본 코딩 지침\n", encoding="utf-8")
    (sb.agent_dir / "APPEND_SYSTEM.md").write_text("[GLOBAL-APPEND-SYSTEM-PI15]\n전역 시스템 추가 지침\n", encoding="utf-8")

    # 1. --approve: 전역(+grep,-write) + 프로젝트(+find,+ls) 델타 병합 + 프로젝트 shellCommandPrefix 우승
    proc1, _, llm1 = sb.run_scripted(
        [
            (
                "tool",
                "bash",
                {"command": 'echo "SCOPE=${PI_SCOPE:-none} GLOBAL=${PI_GLOBAL_ONLY:-none} PROJ=${PI_PROJECT_ONLY:-none}"; pi_tag'},
            ),
            "DONE-1",
        ],
        "환경 점검",
        HERE,
        approve=True,
    )
    check("1) --approve 실행 정상 종료", proc1.returncode == 0, proc1.stderr[-400:])

    tools_merged = llm1.tool_names(llm1.main_requests()[0]) if llm1.main_requests() else []
    check(
        "2) defaultTools 델타 병합: 기본4 + 전역(+grep,-write) + 프로젝트(+find,+ls) = 6개",
        tools_merged == ["bash", "edit", "find", "grep", "ls", "read"],
        str(tools_merged),
    )

    bash_out1 = "\n".join(llm1.tool_results())
    check(
        "3) 프로젝트 shellCommandPrefix가 전역을 덮어쓰고(GLOBAL=none) 별칭(pi_tag)까지 확장함",
        "SCOPE=project" in bash_out1
        and "PROJ=from-project" in bash_out1
        and "GLOBAL=none" in bash_out1
        and "ALIAS-OK-PI15" in bash_out1,
        bash_out1[:500],
    )

    sys1 = system_prompt_text(llm1)
    check(
        "4) AGENTS.md는 전역+프로젝트가 함께 결합되어 시스템 프롬프트에 포함됨",
        "[GLOBAL-AGENTS-PI15]" in sys1 and "[PROJECT-AGENTS-PI15]" in sys1,
        sys1[:500],
    )
    check(
        "5) APPEND_SYSTEM.md는 결합되지 않고 프로젝트 파일이 전역 파일을 대체함",
        "[PROJECT-APPEND-SYSTEM-PI15]" in sys1 and "[GLOBAL-APPEND-SYSTEM-PI15]" not in sys1,
        sys1[-600:],
    )

    # 2. --no-approve: 프로젝트 설정/APPEND_SYSTEM 무시 -> 전역 설정 및 전역 APPEND_SYSTEM 유지 (단 AGENTS.md는 유지!)
    proc2, _, llm2 = sb.run_scripted(
        [
            (
                "tool",
                "bash",
                {"command": 'echo "SCOPE=${PI_SCOPE:-none} GLOBAL=${PI_GLOBAL_ONLY:-none} PROJ=${PI_PROJECT_ONLY:-none}"'},
            ),
            "DONE-2",
        ],
        "비승인 환경 점검",
        HERE,
        approve=False,
    )
    tools_untrusted = llm2.tool_names(llm2.main_requests()[0]) if llm2.main_requests() else []
    bash_out2 = "\n".join(llm2.tool_results())
    sys2 = system_prompt_text(llm2)
    check(
        "6) --no-approve 시 프로젝트 설정 무시: 전역 defaultTools(+grep,-write)와 전역 shellCommandPrefix 적용",
        proc2.returncode == 0
        and tools_untrusted == ["bash", "edit", "grep", "read"]
        and "SCOPE=global" in bash_out2
        and "GLOBAL=from-global" in bash_out2
        and "PROJ=none" in bash_out2,
        f"tools={tools_untrusted} out={bash_out2[:300]}",
    )
    check(
        "7) --no-approve 시 프로젝트 APPEND_SYSTEM.md는 제외되어 전역 APPEND_SYSTEM.md가 적용됨(AGENTS.md는 여전히 로드)",
        "[GLOBAL-APPEND-SYSTEM-PI15]" in sys2
        and "[PROJECT-APPEND-SYSTEM-PI15]" not in sys2
        and "[PROJECT-AGENTS-PI15]" in sys2,
        sys2[-600:],
    )

    # 3. CLI --tools 델타(+write,-bash), 평문 allowlist(read,grep), --exclude-tools(bash,edit) 우선순위 검증
    _, _, llm3a = sb.run_scripted(["OK"], "delta", HERE, approve=True, extra_args=["--tools", "+write,-bash"])
    tools_cli_delta = llm3a.tool_names(llm3a.main_requests()[0]) if llm3a.main_requests() else []
    _, _, llm3b = sb.run_scripted(["OK"], "plain", HERE, approve=True, extra_args=["--tools", "read,grep"])
    tools_cli_plain = llm3b.tool_names(llm3b.main_requests()[0]) if llm3b.main_requests() else []
    _, _, llm3c = sb.run_scripted(["OK"], "exclude", HERE, approve=True, extra_args=["--exclude-tools", "bash,edit"])
    tools_cli_excl = llm3c.tool_names(llm3c.main_requests()[0]) if llm3c.main_requests() else []
    check(
        "8) CLI 도구 우선순위: --tools +write,-bash(델타) / --tools read,grep(전체 교체) / --exclude-tools bash,edit(후처리 제외)",
        tools_cli_delta == ["edit", "find", "grep", "ls", "read", "write"]
        and tools_cli_plain == ["grep", "read"]
        and tools_cli_excl == ["find", "grep", "ls", "read"],
        f"delta={tools_cli_delta} plain={tools_cli_plain} excl={tools_cli_excl}",
    )

    # 4. 프로젝트 defaultTools 평문 교체 vs --append-system-prompt(파일 + 인라인 복수 지정) & --no-context-files
    _, _, llm4 = sb.run_scripted(
        ["OK"],
        "append-prompt",
        HERE,
        approve=True,
        extra_args=[
            "--append-system-prompt", str(HERE / "extra-policy.md"),
            "--append-system-prompt", "[CLI-APPEND-INLINE-PI15] 단발성 인라인 규칙",
        ],
    )
    sys4 = system_prompt_text(llm4)
    check(
        "9) --append-system-prompt 복수 지정 시 파일+인라인이 결합되고 .pi/APPEND_SYSTEM.md를 최우선 대체함",
        "[CLI-APPEND-FILE-PI15]" in sys4
        and "[CLI-APPEND-INLINE-PI15]" in sys4
        and "[PROJECT-APPEND-SYSTEM-PI15]" not in sys4
        and "[GLOBAL-APPEND-SYSTEM-PI15]" not in sys4,
        sys4[-700:],
    )

    _, _, llm5 = sb.run_scripted(["OK"], "no-ctx", HERE, approve=True, extra_args=["--no-context-files"])
    sys5 = system_prompt_text(llm5)
    check(
        "10) --no-context-files(-nc) 지정 시 전역·프로젝트 AGENTS.md 모두 제외되지만 .pi/APPEND_SYSTEM.md는 유지됨",
        "[GLOBAL-AGENTS-PI15]" not in sys5
        and "[PROJECT-AGENTS-PI15]" not in sys5
        and "[PROJECT-APPEND-SYSTEM-PI15]" in sys5,
        sys5[-600:],
    )

    # 5. 샌드박스 임시 프로젝트에서 평문 defaultTools 전체 교체 + AGENTS.override.md 동작 검증
    alt_proj = sb.root / "alt-override-proj"
    (alt_proj / ".pi").mkdir(parents=True)
    (alt_proj / ".pi" / "settings.json").write_text(
        json.dumps({"defaultTools": ["read", "ls"]}), encoding="utf-8"
    )
    (alt_proj / "AGENTS.md").write_text("[ALT-BASE-AGENTS]\n", encoding="utf-8")
    (alt_proj / "AGENTS.override.md").write_text("[ALT-OVERRIDE-AGENTS]\n", encoding="utf-8")
    _, _, llm6 = sb.run_scripted(["OK"], "override-check", alt_proj, approve=True)
    tools_alt = llm6.tool_names(llm6.main_requests()[0]) if llm6.main_requests() else []
    sys6 = system_prompt_text(llm6)
    check(
        "11) 평문 defaultTools(['read','ls'])는 전역을 완전 교체하고, AGENTS.override.md는 같은 폴더 AGENTS.md만 대체(전역 유지)",
        tools_alt == ["ls", "read"]
        and "[ALT-OVERRIDE-AGENTS]" in sys6
        and "[ALT-BASE-AGENTS]" not in sys6
        and "[GLOBAL-AGENTS-PI15]" in sys6,
        f"tools={tools_alt} has_override={'[ALT-OVERRIDE-AGENTS]' in sys6} has_base={'[ALT-BASE-AGENTS]' in sys6}",
    )

finish()
