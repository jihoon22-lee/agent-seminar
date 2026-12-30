"""OMP-21 검증: TTSR 소스(text/thinking/tool), edit vs write, globs+agents 결합 스코프, -r 격리, ttsr.* 설정 및 실시간 스트림 중단 동작."""
from __future__ import annotations

import json
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def triggered(res: dict) -> set[str]:
    return {t.get("name", "") for t in res.get("triggered", [])}


def non_system_messages(req: dict, llm) -> list[tuple[str, str]]:
    return [
        (m.get("role", ""), llm.message_text(m))
        for m in req.get("messages", [])
        if m.get("role") not in ("system", "developer")
    ]


with OmpSandbox("omp-21", config_yml="ttsr:\n  builtinRules: false\n") as sb:
    # 1. --source text vs --source thinking 상호 격리
    t_on_text = sb.ttsr_test(HERE, ["--source", "text", "Draft: TODO_PLACEHOLDER"])
    t_on_think = sb.ttsr_test(HERE, ["--source", "thinking", "Draft: TODO_PLACEHOLDER"])
    th_on_think = sb.ttsr_test(HERE, ["--source", "thinking", "Plan: SKIP_TESTS_SHORTCUT"])
    th_on_text = sb.ttsr_test(HERE, ["--source", "text", "Plan: SKIP_TESTS_SHORTCUT"])
    check(
        "1) --source text vs thinking 격리: 각 규칙이 자신의 스트림 소스에서만 트리거됨",
        triggered(t_on_text) == {"no-text-placeholder"}
        and not triggered(t_on_think)
        and triggered(th_on_think) == {"no-thinking-skip-tests"}
        and not triggered(th_on_text),
        f"t/text={triggered(t_on_text)} t/think={triggered(t_on_think)} th/think={triggered(th_on_think)} th/text={triggered(th_on_text)}",
    )

    # 2. --source tool (--tool write vs edit) + globs + agents (main/scout/reviewer) 결합 스코프 매트릭스
    m_write_rev = sb.ttsr_test(
        HERE, ["--source", "tool", "--tool", "write", "--path", "db/migrations/002_drop.sql", "--agent", "reviewer", "DROP TABLE users;"]
    )
    m_write_scout = sb.ttsr_test(
        HERE, ["--source", "tool", "--tool", "write", "--path", "db/migrations/002_drop.sql", "--agent", "scout", "TRUNCATE TABLE logs;"]
    )
    m_edit_rev = sb.ttsr_test(
        HERE, ["--source", "tool", "--tool", "edit", "--path", "db/migrations/002_drop.sql", "--agent", "reviewer", "DROP TABLE users;"]
    )
    m_wrong_glob = sb.ttsr_test(
        HERE, ["--source", "tool", "--tool", "write", "--path", "src/query.sql", "--agent", "reviewer", "DROP TABLE users;"]
    )
    m_main_agent = sb.ttsr_test(
        HERE, ["--source", "tool", "--tool", "write", "--path", "db/migrations/002_drop.sql", "--agent", "main", "DROP TABLE users;"]
    )
    check(
        "2) tool(write vs edit) + globs + agents 결합 스코프: 조건 3개 모두 일치할 때만 트리거",
        triggered(m_write_rev) == {"migration-write-reviewers"}
        and triggered(m_write_scout) == {"migration-write-reviewers"}
        and not triggered(m_edit_rev)
        and not triggered(m_wrong_glob)
        and not triggered(m_main_agent),
        f"rev={triggered(m_write_rev)} scout={triggered(m_write_scout)} edit={triggered(m_edit_rev)} glob={triggered(m_wrong_glob)} main={triggered(m_main_agent)}",
    )

    # 3. -r <rule.md> 단독 규칙 테스트: 프로젝트 .omp/rules/ 탐색을 건너뛰고 지정 파일 1개만 평가
    iso_res = sb.ttsr_test(
        HERE,
        [
            "-r", str(HERE / "standalone-rule/isolated-token.md"),
            "--source", "text",
            "ISOLATED_FORBIDDEN_TOKEN and TODO_PLACEHOLDER",
        ],
    )
    check(
        "3) -r 단독 룰 테스트: 프로젝트 룰(no-text-placeholder)을 건너뛰고 isolated-token만 평가",
        triggered(iso_res) == {"isolated-token"},
        str(iso_res),
    )

    # 4. ttsr.* 6종 설정 키가 config.yml에서 정확히 반영되는지 config list --json 검증
    sb.write_config(
        "ttsr:\n"
        "  enabled: true\n"
        "  builtinRules: false\n"
        "  contextMode: keep\n"
        "  interruptMode: tool-only\n"
        "  repeatMode: after-gap\n"
        "  repeatGap: 3\n"
        "  disabledRules:\n"
        "    - no-thinking-skip-tests\n"
    )
    cfg = sb.config_list(HERE)
    check(
        "4) omp config list --json에 ttsr 6종 설정(enabled/contextMode/interruptMode/repeatMode/repeatGap/disabledRules) 반영",
        cfg["ttsr.enabled"]["value"] is True
        and cfg["ttsr.contextMode"]["value"] == "keep"
        and cfg["ttsr.interruptMode"]["value"] == "tool-only"
        and cfg["ttsr.repeatMode"]["value"] == "after-gap"
        and cfg["ttsr.repeatGap"]["value"] == 3
        and cfg["ttsr.disabledRules"]["value"] == ["no-thinking-skip-tests"],
        str({k: cfg[k]["value"] for k in cfg if k.startswith("ttsr.")}),
    )

    # 5. ttsr.disabledRules 런타임 효과: 목록 제외 + 실시간 스트림에서도 미트리거
    sb.write_config("ttsr:\n  enabled: true\n  builtinRules: false\n  disabledRules:\n    - no-text-placeholder\n")
    listed_names = {r["name"] for r in sb.ttsr_list(HERE)}
    proc_dis, _, llm_dis = sb.run_scripted(["Reply with TODO_PLACEHOLDER"], "hi", HERE)
    check(
        "5) ttsr.disabledRules=[no-text-placeholder]: ttsr list에서 제외되고 라이브 스트림도 1턴으로 통과",
        proc_dis.returncode == 0
        and "no-text-placeholder" not in listed_names
        and "no-bash-rm-rf" in listed_names
        and len(llm_dis.main_requests()) == 1,
        f"listed={listed_names} reqs={len(llm_dis.main_requests())}",
    )

    # 6. 라이브 스트림 TTSR (text, contextMode=discard): 위반 텍스트를 폐기하고 <system-interrupt> 주입 후 재요청
    sb.write_config(
        "ttsr:\n"
        "  enabled: true\n"
        "  builtinRules: false\n"
        "  interruptMode: always\n"
        "  contextMode: discard\n"
        "  repeatMode: once\n"
    )
    proc_disc, _, llm_disc = sb.run_scripted(
        ["Draft contains TODO_PLACEHOLDER right here.", "Final verified answer without placeholders."],
        "요약해줘",
        HERE,
    )
    reqs_disc = llm_disc.main_requests()
    msgs_disc_2 = non_system_messages(reqs_disc[1], llm_disc) if len(reqs_disc) >= 2 else []
    check(
        "6) 라이브 스트림 contextMode=discard: 위반 assistant 출력을 버리고 <system-interrupt rule='no-text-placeholder'> 주입",
        proc_disc.returncode == 0
        and len(reqs_disc) == 2
        and not any(role == "assistant" and "TODO_PLACEHOLDER" in txt for role, txt in msgs_disc_2)
        and any('<system-interrupt reason="rule_violation" rule="no-text-placeholder"' in txt for _, txt in msgs_disc_2),
        f"reqs={len(reqs_disc)} msgs2={msgs_disc_2}",
    )

    # 7. 라이브 스트림 TTSR (text, contextMode=keep): 위반 assistant 출력을 유지한 채 <system-interrupt> 추가
    sb.write_config(
        "ttsr:\n"
        "  enabled: true\n"
        "  builtinRules: false\n"
        "  interruptMode: always\n"
        "  contextMode: keep\n"
        "  repeatMode: once\n"
    )
    proc_keep, _, llm_keep = sb.run_scripted(
        ["Draft contains TODO_PLACEHOLDER right here.", "Final verified answer without placeholders."],
        "요약해줘",
        HERE,
    )
    reqs_keep = llm_keep.main_requests()
    msgs_keep_2 = non_system_messages(reqs_keep[1], llm_keep) if len(reqs_keep) >= 2 else []
    check(
        "7) 라이브 스트림 contextMode=keep: 이전 assistant 출력을 컨텍스트에 유지한 채 <system-interrupt> 주입",
        proc_keep.returncode == 0
        and len(reqs_keep) == 2
        and any(role == "assistant" and "TODO_PLACEHOLDER" in txt for role, txt in msgs_keep_2)
        and any('<system-interrupt reason="rule_violation" rule="no-text-placeholder"' in txt for _, txt in msgs_keep_2),
        f"reqs={len(reqs_keep)} msgs2={msgs_keep_2}",
    )

    # 8. 라이브 스트림 TTSR (tool:bash, interruptMode=always): 위험 패턴의 bash 도구를 실행 전에 중단
    sb.write_config(
        "ttsr:\n"
        "  enabled: true\n"
        "  builtinRules: false\n"
        "  interruptMode: always\n"
        "  contextMode: discard\n"
    )
    proc_bash, _, llm_bash = sb.run_scripted(
        [("tool", "bash", {"command": 'echo "rm -rf dry-run-marker"'}), "SAFE_AFTER_BASH_INTERRUPT"],
        "정리해줘",
        HERE,
    )
    reqs_bash = llm_bash.main_requests()
    req2_bash_msgs = "\n".join(llm_bash.message_text(m) for m in reqs_bash[1].get("messages", [])) if len(reqs_bash) >= 2 else ""
    check(
        "8) 라이브 스트림 tool:bash (interruptMode=always): bash 실행 전에 중단(tool_results=[])하고 rule='no-bash-rm-rf' 주입",
        proc_bash.returncode == 0
        and len(reqs_bash) == 2
        and llm_bash.tool_results() == []
        and 'rule="no-bash-rm-rf"' in req2_bash_msgs,
        f"reqs={len(reqs_bash)} results={llm_bash.tool_results()} req2_tail={req2_bash_msgs[-300:]}",
    )

    # 9. interruptMode 대조: tool-only는 bash를 실행 전 중단, prose-only와 never는 bash 실행 후 경고 주입
    mode_results = {}
    for imode in ("tool-only", "prose-only", "never"):
        sb.write_config(
            f"ttsr:\n  enabled: true\n  builtinRules: false\n  interruptMode: {imode}\n  contextMode: discard\n"
        )
        p_m, _, l_m = sb.run_scripted(
            [("tool", "bash", {"command": 'echo "rm -rf dry-run-marker"'}), "DONE"],
            "테스트",
            HERE,
        )
        mode_results[imode] = (p_m.returncode, len(l_m.main_requests()), bool(l_m.tool_results()))
    check(
        "9) ttsr.interruptMode 대조: tool-only는 bash 사전 중단(ran=False), prose-only/never는 실행 후 경고(ran=True)",
        mode_results["tool-only"] == (0, 2, False)
        and mode_results["prose-only"] == (0, 2, True)
        and mode_results["never"] == (0, 2, True),
        str(mode_results),
    )

    # 10. repeatMode 대조: once는 세션당 1회만 중단(2요청), after-gap(repeatGap:0)은 반복 위반 시 매번 중단(3요청)
    sb.write_config(
        "ttsr:\n  enabled: true\n  builtinRules: false\n  interruptMode: always\n  contextMode: discard\n  repeatMode: once\n"
    )
    p_once, _, l_once = sb.run_scripted(
        ["First TODO_PLACEHOLDER", "Second TODO_PLACEHOLDER", "Finally CLEAN"],
        "반복 테스트",
        HERE,
    )
    sb.write_config(
        "ttsr:\n  enabled: true\n  builtinRules: false\n  interruptMode: always\n  contextMode: discard\n  repeatMode: after-gap\n  repeatGap: 0\n"
    )
    p_gap, _, l_gap = sb.run_scripted(
        ["First TODO_PLACEHOLDER", "Second TODO_PLACEHOLDER", "Finally CLEAN"],
        "반복 테스트",
        HERE,
    )
    check(
        "10) ttsr.repeatMode 대조: once는 1회만 중단(reqs=2), after-gap(repeatGap:0)은 재위반도 재중단(reqs=3)",
        p_once.returncode == 0
        and len(l_once.main_requests()) == 2
        and p_gap.returncode == 0
        and len(l_gap.main_requests()) == 3,
        f"once={len(l_once.main_requests())} after_gap={len(l_gap.main_requests())}",
    )

    # 11. ttsr.enabled: false 마스터 스위치 — 모든 라이브 TTSR 중단 비활성화
    sb.write_config("ttsr:\n  enabled: false\n  builtinRules: false\n")
    p_off, _, l_off = sb.run_scripted(["Reply with TODO_PLACEHOLDER", "NEVER_REACHED"], "마스터 오프", HERE)
    check(
        "11) ttsr.enabled: false 마스터 스위치: 위반 텍스트에도 중단 없이 1요청으로 종료",
        p_off.returncode == 0 and len(l_off.main_requests()) == 1,
        f"rc={p_off.returncode} reqs={len(l_off.main_requests())}",
    )

finish()
