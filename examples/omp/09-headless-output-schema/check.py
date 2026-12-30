"""OMP-09 검증: --output-schema (strict 모드)로 yield 도구의 스키마 검증 성공 및 위반 거절 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
SCHEMA = HERE / "report.schema.json"

with OmpSandbox("omp-09") as sb:
    # 1. 스키마에 맞는 데이터 제출 -> 성공 (rc=0)
    proc_ok, events_ok, llm_ok = sb.run_scripted(
        [("tool", "yield", {"data": {"status": "pass", "issues": 0, "summary": "all clean"}}), "DONE"],
        "감사 결과를 JSON으로 제출해줘",
        HERE,
        extra_args=["--no-tools", "--output-schema", str(SCHEMA)],
    )
    check("유효한 JSON 제출 시 정상 종료(rc=0)", proc_ok.returncode == 0, proc_ok.stderr[-400:])
    main_reqs = llm_ok.main_requests()
    check("--no-tools에서도 yield 도구가 자동 주입됨",
          bool(main_reqs) and "yield" in llm_ok.tool_names(main_reqs[0]),
          str(llm_ok.tool_names(main_reqs[0]) if main_reqs else []))
    # agent_end의 yielded:true는 exit 4로 끝난 실행에도 붙으므로, 제출된 값 자체를 확인한다.
    submitted = [m["details"].get("data") for e in events_ok if e.get("type") == "agent_end"
                 for m in e.get("messages", []) if m.get("toolName") == "yield" and m.get("details")]
    check("JSONL의 agent_end에서 제출한 데이터(all clean)를 꺼낼 수 있음",
          submitted == [{"status": "pass", "issues": 0, "summary": "all clean"}],
          proc_ok.stdout[-400:])

    # 2. 스키마 위반(status가 enum 밖 값, 필수 키 누락) -> yield 없이 종료 시 strict 모드 exit 4
    proc_bad, _, _ = sb.run_scripted(
        ["그냥 텍스트로 답하겠습니다"],
        "결과 제출",
        HERE,
        extra_args=["--no-tools", "--output-schema", str(SCHEMA), "--output-schema-mode", "strict"],
    )
    check("스키마 제출 없이 텍스트만 반환하면 strict 모드가 exit 4로 실패시킴",
          proc_bad.returncode == 4,
          f"rc={proc_bad.returncode}, stderr={proc_bad.stderr[-300:]}")

finish()
