"""V2-29 검증: ctx.session.instructions.entry + ctx.session.hook(prompt/context/compaction/title) + ctx.aisdk.hook."""
from __future__ import annotations

import json
import pathlib
import shutil
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def read_jsonl(path: pathlib.Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def system_text(request: dict) -> str:
    parts: list[str] = []
    for msg in request.get("messages", []):
        if msg.get("role") == "system":
            content = msg.get("content")
            if isinstance(content, list):
                parts.extend(p.get("text", "") for p in content if isinstance(p, dict))
            elif isinstance(content, str):
                parts.append(content)
    return "\n".join(parts)


tmp_root = pathlib.Path(tempfile.mkdtemp(prefix="v2-29-session-"))
try:
    proj = tmp_root / "workspace"
    proj.mkdir()
    shutil.copytree(HERE / ".opencode", proj / ".opencode")
    log_path = proj / "logs" / "session-hooks.jsonl"
    temp_alert = proj / ".opencode" / "temp-alert.md"
    ws_file = proj / ".opencode" / "workspace-context.md"

    with OpenCodeV2Sandbox("v2-29") as sb:
        # 1. 기본 실행 + 임시 경보(temp-alert.md) 존재 시:
        #    instructions.entry.put 2건 + session.hook("context")가 첫 LLM 요청에 모두 도착해야 함
        temp_alert.write_text("[TEMP-ALERT-V29] 배포 동결 중 — 핫픽스 외 머지 보류\n", encoding="utf-8")
        proc1, _, llm1 = sb.run_scripted(["ACK-1"], "현재 작업 규칙을 알려줘", proj)
        check("1차 실행(동적 지시 + 임시 경보) 정상 종료", proc1.returncode == 0, proc1.stderr[-400:])

        reqs1 = llm1.main_requests()
        sys1 = system_text(reqs1[0]) if reqs1 else ""
        check(
            "ctx.session.instructions.entry.put('workspace-brief')가 첫 LLM 요청 system 프롬프트에 <context> 태그로 도착",
            '<context key="workspace-brief">' in sys1 and "[WORKSPACE-CTX-V29]" in sys1,
            sys1[-600:],
        )
        check(
            "임시 경보(temp-alert) 항목도 첫 LLM 요청 system 프롬프트에 함께 주입됨",
            '<context key="temp-alert">' in sys1 and "[TEMP-ALERT-V29]" in sys1,
            sys1[-600:],
        )
        check(
            "ctx.session.hook('context')가 주입한 [CONTEXT-HOOK-V29] 마커(alertActive=true)가 첫 LLM 요청에 도착",
            "[CONTEXT-HOOK-V29] turn=1" in sys1 and "model=echo" in sys1 and "alertActive=true" in sys1,
            sys1[-600:],
        )

        recs1 = read_jsonl(log_path)
        prompt_rec = next((r for r in recs1 if r.get("kind") == "session.prompt"), {})
        session_id = str(prompt_rec.get("sessionID", ""))
        check(
            "로그에 session.prompt, session.context, session.title 및 aisdk.registered(sdk/language) 기록됨",
            bool(session_id)
            and set(prompt_rec.get("entryKeys", [])) == {"workspace-brief", "temp-alert"}
            and any(r.get("kind") == "session.context" for r in recs1)
            and any(r.get("kind") == "session.title" for r in recs1)
            and any(r.get("kind") == "aisdk.registered" and r.get("hooks") == ["sdk", "language"] for r in recs1),
            str(recs1),
        )

        # 2. 같은 세션을 이어서(--session) 실행하되 temp-alert.md를 삭제하고 workspace-context.md를 갱신:
        #    - instructions.entry.remove('temp-alert')로 세션 엔트리 목록에서 제거됨
        #    - 기존 세션의 <context> 접두사는 프롬프트 캐시 안정성을 위해 유지되는 반면,
        #      ctx.session.hook('context')는 alertActive=false를 즉시 반영함!
        temp_alert.unlink()
        ws_file.write_text("[WORKSPACE-CTX-UPDATED] 새 작업 범위: 알림 서비스(src/notify/)\n", encoding="utf-8")
        proc2, _, llm2 = sb.run_scripted(
            ["ACK-2"],
            "갱신된 작업 맥락 확인해줘",
            proj,
            extra_args=["--session", session_id],
        )
        check("2차 실행(--session 재개 + 지시 제거) 정상 종료", proc2.returncode == 0, proc2.stderr[-400:])
        recs2 = read_jsonl(log_path)[len(recs1):]
        prompt_rec2 = next((r for r in recs2 if r.get("kind") == "session.prompt"), {})
        reqs2 = llm2.main_requests()
        sys2 = system_text(reqs2[0]) if reqs2 else ""
        check(
            "재개 세션에서 instructions.entry.remove('temp-alert')가 엔트리 목록에서 제거되고 context 훅은 alertActive=false 즉시 반영",
            prompt_rec2.get("entryKeys") == ["workspace-brief"]
            and "alertActive=false" in sys2,
            f"prompt_rec2={prompt_rec2} | sys2={sys2[-400:]}",
        )

        # 3. 새 세션에서는 갱신된 workspace-brief만 주입되고 삭제된 temp-alert는 완전히 제외됨
        proc3_new, _, llm3_new = sb.run_scripted(["ACK-NEW"], "새 세션 맥락 확인", proj)
        reqs3_new = llm3_new.main_requests()
        sys3_new = system_text(reqs3_new[0]) if reqs3_new else ""
        check(
            "새 세션에서는 갱신된 [WORKSPACE-CTX-UPDATED]가 주입되고 삭제된 [TEMP-ALERT-V29]는 시스템 프롬프트에 없음",
            proc3_new.returncode == 0
            and "[WORKSPACE-CTX-UPDATED]" in sys3_new
            and "[WORKSPACE-CTX-V29]" not in sys3_new
            and "[TEMP-ALERT-V29]" not in sys3_new,
            sys3_new[-600:],
        )

        # 4. 세션 압축(ctx.session.compact) 트리거 -> ctx.session.hook("compaction") 발동 및 고정 사실 도착 검증
        proc4, _, llm4 = sb.run_scripted(
            [("tool", "shell", {"command": "echo trigger-compact", "description": "compact trigger"}), "ACK-4"],
            "세션 압축 테스트",
            proj,
            extra_env={"TRIGGER_COMPACT_ON_TOOL": "1"},
        )
        check("4차 실행(세션 압축 트리거) 정상 종료", proc4.returncode == 0, proc4.stderr[-400:])
        recs_all = read_jsonl(log_path)
        compact_recs = [r for r in recs_all if r.get("kind") == "session.compaction"]
        check(
            "ctx.session.compact() 실행으로 ctx.session.hook('compaction')이 호출되고 compaction-facts.md가 주입됨",
            bool(compact_recs) and compact_recs[-1].get("injectedFacts") is True,
            str(compact_recs),
        )
        check(
            "압축 훅이 주입한 [COMPACTION-FACT-V29] 마커가 실제 FakeLLM 요청 본문에 도착함",
            "[COMPACTION-FACT-V29]" in llm4.all_text(),
            f"total_reqs={len(llm4.requests)}",
        )
finally:
    shutil.rmtree(tmp_root, ignore_errors=True)

finish()
