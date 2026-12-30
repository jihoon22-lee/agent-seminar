"""V2-05 검증: mcp.servers 로컬 stdio 서버의 Code Mode(execute) 호출과 <tool-repair> 자동 복구 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OpenCodeV2Sandbox("v2-05") as sb:
    # 1. Code Mode execute 도구를 통한 정상 호출
    proc, events, llm = sb.run_scripted(
        [
            ("tool", "execute", {"code": 'const r = await tools.glossary.lookup_term({ term: "롤백" }); return r;'}),
            ("tool", "glossary_lookup_term", {"term": "ADR"}),
            "DONE",
        ],
        "용어 조회",
        HERE,
    )
    check("opencode run 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    reqs = llm.main_requests()
    check("메인 요청의 도구 목록에 execute가 포함되고 glossary_*는 직접 선언되지 않음(Code Mode)",
          bool(reqs) and "execute" in llm.tool_names(reqs[0]) and "glossary_lookup_term" not in llm.tool_names(reqs[0]),
          str(llm.tool_names(reqs[0]) if reqs else []))
    results = llm.tool_results()
    check("execute 내부에서 tools.glossary.lookup_term('롤백') 호출 성공",
          any("직전의 정상 버전" in r for r in results),
          str(results)[:400])
    check("직접 호출(glossary_lookup_term) 시 v2가 <tool-repair>로 자동 복구 후 결과 반환",
          any("<tool-repair>" in r and "Architecture Decision Record" in r for r in results),
          str(results)[:600])

finish()
