"""V2-08 검증: ctx.storage + ctx.shell.hook('create.before') + ctx.tool.hook('execute.after') 확인."""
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
    with OpenCodeV2Sandbox("v2-08") as sb:
        proc, events, llm = sb.run_scripted(
            [("tool", "shell", {"command": "echo TRACE=$SEMINAR_TRACE_ID", "description": "print env"}), "DONE"],
            "print trace id",
            HERE,
        )
        check("opencode run 정상 종료", proc.returncode == 0, proc.stderr[-400:])
        results = llm.tool_results()
        check("ctx.shell.hook이 주입한 SEMINAR_TRACE_ID가 셸에서 출력됨",
              any("TRACE=trace-v2-demo" in r for r in results),
              str(results))

        audit_file = LOGS / "audit.jsonl"
        check("logs/audit.jsonl 감사 로그 생성됨", audit_file.exists())
        records = [json.loads(line) for line in audit_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        check("ctx.storage bootCount 저장·조회 성공",
              any(r.get("kind") == "storage" and r.get("bootCount") == 1 for r in records),
              str(records))
        check("execute.after 감사 로그에 shell 호출 기록됨",
              any(r.get("kind") == "tool.after" and r.get("tool") == "shell" for r in records),
              str(records))
finally:
    shutil.rmtree(LOGS, ignore_errors=True)

finish()
