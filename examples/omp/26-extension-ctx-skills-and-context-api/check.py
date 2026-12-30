"""OMP-26 검증: OMP 전용 ctx API(hideSkill/unhideSkill, addAdditionalContext,
getContextUsage/getContextBreakdown/getSystemPrompt, invokeTool)와 context 훅 비파괴 프루닝 확인."""
import sys

sys.dont_write_bytecode = True

import json
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import FakeLLM, OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
VERBOSE_LOG = HERE / "fixtures" / "verbose-dump.log"


def system_text(request: dict) -> str:
    parts = []
    for msg in request.get("messages", []):
        if msg.get("role") == "system":
            parts.append(FakeLLM.message_text(msg))
    return "\n".join(parts)


def user_texts(request: dict) -> list[str]:
    return [FakeLLM.message_text(m) for m in request.get("messages", []) if m.get("role") == "user"]


def tool_texts(request: dict) -> list[str]:
    return [FakeLLM.message_text(m) for m in request.get("messages", []) if m.get("role") == "tool"]


with OmpSandbox("omp-26") as sb:
    sessions_dir = sb.root / "sessions"
    sessions_dir.mkdir()
    ctx_log = sb.root / "ctx-telemetry.jsonl"

    with FakeLLM(
        script=[
            # Turn 0 -> hide incident-playbook
            ("tool", "skill_visibility", {"name": "incident-playbook", "action": "hide"}),
            # Turn 1 -> read hidden skill via skill:// (delegated through ctx.invokeTool!)
            ("tool", "read", {"path": "skill://incident-playbook"}),
            # Turn 2 -> read verbose log (> 500 chars -> pruned by context hook before Turn 3)
            ("tool", "read", {"path": str(VERBOSE_LOG)}),
            # Turn 3 -> inspect context usage, breakdown, and systemPrompt blocks
            ("tool", "context_telemetry", {"label": "after-prune"}),
            # Turn 4 -> unhide incident-playbook so Turn 5 sees it again
            ("tool", "skill_visibility", {"name": "incident-playbook", "action": "unhide"}),
            "OMP-26-COMPLETE",
        ]
    ) as llm:
        sb.write_models(llm.omp_models_yml())
        proc = sb.omp(
            [
                "-p",
                "--mode", "json",
                "--session-dir", str(sessions_dir),
                "--no-lsp",
                "--no-title",
                "--no-judge",
                "--no-spotlight",
                "--offline",
                "--model", "fake/echo",
                "OMP-26 ctx API 전체 검증 실행",
            ],
            HERE,
            extra_env={"OMP_CTX_LOG": str(ctx_log)},
        )

        reqs = llm.main_requests()
        check("omp 실행 정상 종료 및 6회 LLM 요청 완주", proc.returncode == 0 and len(reqs) == 6,
              f"rc={proc.returncode}, reqs={len(reqs)}, stderr={proc.stderr[-400:]}")

        # 1. hideSkill / unhideSkill 검증
        check("초기 REQ 0 시스템 프롬프트 <skills>에 incident-playbook 노출됨",
              "incident-playbook" in system_text(reqs[0]))
        check("ctx.hideSkill() 호출 직후 REQ 1~4 시스템 프롬프트에서 incident-playbook 숨겨짐",
              all("incident-playbook" not in system_text(reqs[i]) for i in (1, 2, 3, 4)),
              str([("incident-playbook" in system_text(r)) for r in reqs]))
        check("ctx.unhideSkill() 호출 직후 REQ 5 시스템 프롬프트에 incident-playbook 복원됨",
              "incident-playbook" in system_text(reqs[5]))

        # 2. ctx.invokeTool() 위임 + 숨겨진 skill:// 직접 읽기 검증
        t2_tools = tool_texts(reqs[2])
        check("숨겨진 스킬도 오버라이드된 read -> ctx.invokeTool()로 skill://incident-playbook 읽기 성공",
              any("SOP-INCIDENT-26-VERIFIED" in t for t in t2_tools),
              str(t2_tools)[:500])

        # 3. ctx.addAdditionalContext() 런타임 컨텍스트 주입 검증
        u2_users = user_texts(reqs[2])
        check("ctx.addAdditionalContext()가 다음 턴(REQ 2) 사용자 컨텍스트로 [OMP-CTX-NOTE]를 주입함",
              any("[OMP-CTX-NOTE] audited_read path=skill://incident-playbook" in u for u in u2_users),
              str(u2_users)[:500])

        # 4. pi.on("context") 비파괴 프루닝 검증 (LLM 요청 vs 디스크 세션 JSONL)
        t3_tools = tool_texts(reqs[3])
        check("pi.on('context')가 대용량 verbose-dump.log 결과를 LLM 전송 직전 [CONTEXT-PRUNED]로 축약함",
              any("[CONTEXT-PRUNED tool=read" in t for t in t3_tools)
              and all("VERBOSE_DIAGNOSTIC_SEGMENT_KAPPA" not in t for t in t3_tools),
              str(t3_tools)[:500])

        sess_files = sorted(sessions_dir.rglob("*.jsonl"))
        sess_raw = sess_files[0].read_text(encoding="utf-8") if sess_files else ""
        check("비파괴 증명: 디스크 세션 JSONL에는 원본 VERBOSE_DIAGNOSTIC_SEGMENT_KAPPA가 그대로 보존됨",
              "VERBOSE_DIAGNOSTIC_SEGMENT_KAPPA" in sess_raw and "[CONTEXT-PRUNED" not in sess_raw,
              f"session_files={sess_files}")

        # 5. ctx.getContextUsage() / await ctx.getContextBreakdown() / ctx.getSystemPrompt() 검증
        telemetry_events = [
            json.loads(line)
            for line in ctx_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        telem = next((e for e in telemetry_events if e.get("tag") == "context_telemetry"), {})
        usage = telem.get("usage") or {}
        bd = telem.get("breakdownSummary") or {}
        sp = telem.get("systemPrompt") or {}

        check("ctx.getContextUsage()가 tokens/contextWindow/percent를 동기 반환함",
              usage.get("contextWindow") == 128000
              and isinstance(usage.get("tokens"), (int, float))
              and usage.get("tokens", 0) > 0
              and isinstance(usage.get("percent"), (int, float)),
              str(usage))
        check("await ctx.getContextBreakdown()이 카테고리별 토큰 분해(systemPrompt·systemTools·skills·messages)를 반환함",
              bd.get("contextWindow") == 128000
              and bd.get("usedTokens", 0) > 0
              and bd.get("freeTokens", 0) > 0
              and {"systemPrompt", "systemTools", "skills", "messages"}.issubset(set(bd.get("categoryIds") or [])),
              str(bd))
        check("ctx.getSystemPrompt()가 string[] 블록 배열을 반환하고 invokeTool 플래그가 참임",
              sp.get("isArray") is True
              and sp.get("blockCount", 0) >= 1
              and any(e.get("tag") == "audited_read" and e.get("hasInvokeTool") is True for e in telemetry_events),
              str(sp))

finish()
