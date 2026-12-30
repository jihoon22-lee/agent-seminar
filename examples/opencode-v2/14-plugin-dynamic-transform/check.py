"""V2-14 검증: ctx.tool.transform(reg.update)으로 내장 read 도구 설명 주입 및 ctx.skill/agent 인트로스펙션 확인."""
import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
LOGS = HERE / "logs"
shutil.rmtree(LOGS, ignore_errors=True)

try:
    with OpenCodeV2Sandbox("v2-14") as sb:
        proc, _, llm = sb.run_scripted(["OK"], "안녕", HERE)
        check("opencode run 정상 종료", proc.returncode == 0, proc.stderr[-400:])
        reqs = llm.main_requests()
        tools = llm.tool_names(reqs[0]) if reqs else []
        read_tool = next((t["function"] for t in (reqs[0].get("tools", []) if reqs else []) if t["function"]["name"] == "read"), {})
        check("내장 read 도구 설명에 [TEAM-HINT: ...] 문구가 동적 주입됨",
              "[TEAM-HINT:" in str(read_tool.get("description", "")),
              str(read_tool.get("description", ""))[-240:])
        check("reg.remove('websearch')로 websearch 도구가 모델 목록에서 제거됨",
              "websearch" not in tools,
              str(tools))

        trace = LOGS / "transform.jsonl"
        check("logs/transform.jsonl 인트로스펙션 기록 생성됨", trace.exists())
        recs = [json.loads(l) for l in trace.read_text(encoding="utf-8").splitlines() if l.strip()]
        inv = next((r for r in recs if r.get("kind") == "inventory"), {})
        check("ctx.app.version(2.x)과 ctx.agent.list()(build 포함) 조회 성공",
              str(inv.get("appVersion", "")).startswith("2.") and "build" in (inv.get("agentIds") or []),
              str(inv))
finally:
    shutil.rmtree(LOGS, ignore_errors=True)

finish()
