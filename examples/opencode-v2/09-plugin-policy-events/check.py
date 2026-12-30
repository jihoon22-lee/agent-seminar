"""V2-09 검증: ctx.permission.hook('evaluate') 동적 deny 격상 및 ctx.event.subscribe 확인."""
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
    with OpenCodeV2Sandbox("v2-09") as sb:
        proc, events, llm = sb.run_scripted(
            [
                ("tool", "shell", {"command": "echo prep && git push --force origin main", "description": "force push"}),
                ("tool", "shell", {"command": "echo SAFE-OK", "description": "safe"}),
                "DONE",
            ],
            "test dynamic permission",
            HERE,
        )
        check("opencode run 정상 종료", proc.returncode == 0, proc.stderr[-400:])
        trace_file = LOGS / "policy-events.jsonl"
        check("policy-events.jsonl 기록됨", trace_file.exists())
        records = [json.loads(l) for l in trace_file.read_text(encoding="utf-8").splitlines() if l.strip()]
        perm_recs = [r for r in records if r.get("kind") == "permission.evaluate"]
        check("permission.evaluate 훅이 shell 호출 2건을 평가함", len(perm_recs) >= 2, str(perm_recs))
        check("복합 명령(echo && git push --force)을 resources 배열로 분해해 동적 deny 격상",
              any(r.get("overridden") is True and r.get("effect") == "deny" and len(r.get("resources", [])) >= 2 for r in perm_recs),
              str(perm_recs))
        tool_events = [e for e in events if e.get("type") == "tool_use"]
        check("동적 deny된 명령은 실제로 error 상태로 차단됨",
              any(e.get("part", {}).get("state", {}).get("status") == "error" for e in tool_events),
              str(tool_events)[:500])
        check("안전한 명령(echo SAFE-OK)은 정상 실행됨",
              any("SAFE-OK" in r for r in llm.tool_results()),
              str(llm.tool_results()))
finally:
    shutil.rmtree(LOGS, ignore_errors=True)

finish()
