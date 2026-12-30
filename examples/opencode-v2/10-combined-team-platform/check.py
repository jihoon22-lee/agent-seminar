"""V2-10 검증: Policy + Skill + Code Mode MCP + Plugin.define 쓰기 가드 & 감사 로그 종합 테스트."""
import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
LOGS = HERE / "logs"
REPORTS = HERE / "reports"
shutil.rmtree(LOGS, ignore_errors=True)
shutil.rmtree(REPORTS, ignore_errors=True)
REPORTS.mkdir(exist_ok=True)

try:
    with OpenCodeV2Sandbox("v2-10") as sb:
        proc, events, llm = sb.run_scripted(
            [
                ("tool", "skill", {"id": "incident-triage"}),
                ("tool", "execute", {"code": 'return await tools.tickets.list_open({ service: "payment" });'}),
                ("tool", "write", {"path": str(HERE / "outside.md"), "content": "should fail"}),
                ("tool", "write", {"path": str(REPORTS / "inc-401.md"), "content": "# [INCIDENT-REPORT]\nINC-401 payment P1\n"}),
                "REPORT-DONE",
            ],
            "payment 장애 분석해줘",
            HERE,
        )
        check("종합 워크플로우 정상 종료", proc.returncode == 0, proc.stderr[-400:])
        results = llm.tool_results()
        check("1) incident-triage 스킬 본문 로드됨", any("[INCIDENT-REPORT]" in r for r in results))
        check("2) Code Mode MCP로 INC-401 티켓 조회됨", any("INC-401" in r for r in results), str(results)[:500])
        check("3) reports/ 바깥(outside.md) 쓰기가 플러그인에 의해 차단됨",
              not (HERE / "outside.md").exists() and any("[incident-guard]" in r for r in results),
              str(results)[:600])
        check("4) reports/inc-401.md 보고서 정상 생성됨",
              (REPORTS / "inc-401.md").exists() and "INC-401" in (REPORTS / "inc-401.md").read_text(encoding="utf-8"))

        audit = [json.loads(l) for l in (LOGS / "incident-audit.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        tools_logged = {r.get("tool") for r in audit}
        check("5) 감사 로그에 skill, execute, write 및 내부 MCP 호출(tickets_list_open) 기록됨",
              {"skill", "execute", "write", "tickets_list_open"} <= tools_logged,
              str(tools_logged))
finally:
    (HERE / "outside.md").unlink(missing_ok=True)
    shutil.rmtree(LOGS, ignore_errors=True)
    shutil.rmtree(REPORTS, ignore_errors=True)

finish()
