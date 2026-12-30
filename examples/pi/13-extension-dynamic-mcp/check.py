"""PI-13 검증: pi.registerMcpServer() 동적 등록 및 codemode 내부 MCP 호출의 parentToolCallId 확인."""
import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
LOGS = HERE / "logs"
shutil.rmtree(LOGS, ignore_errors=True)

SCRIPT = 'const r = await tools.mcp__dyn_catalog__search({ q: "SVC-020" }); return r.content[0].text;'

try:
    with PiSandbox("pi-13") as sb:
        proc, _, llm = sb.run_scripted(
            [("tool", "codemode", {"code": SCRIPT}), "DYN-MCP-DONE"],
            "동적 등록된 MCP로 SVC-020 검색",
            HERE,
            approve=True,
        )
        check("pi 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
        results = llm.tool_results()
        check("registerMcpServer로 등록한 dyn_catalog에서 SVC-020 조회 성공",
              any("SVC-020" in r for r in results),
              str(results)[:500])
        trace_file = LOGS / "codemode-trace.jsonl"
        check("logs/codemode-trace.jsonl 생성됨", trace_file.exists())
        recs = [json.loads(l) for l in trace_file.read_text(encoding="utf-8").splitlines() if l.strip()]
        check("바깥 codemode와 안쪽 mcp__dyn_catalog__search 모두 tool_call 훅 통과",
              any(r.get("toolName") == "codemode" for r in recs)
              and any(r.get("toolName") == "mcp__dyn_catalog__search" for r in recs),
              str(recs))
        check("안쪽 MCP 호출에 parentToolCallId가 설정되어 codemode 경유 호출임을 식별 가능",
              any(r.get("toolName") == "mcp__dyn_catalog__search" and r.get("parentToolCallId") for r in recs),
              str(recs))
finally:
    shutil.rmtree(LOGS, ignore_errors=True)

finish()
