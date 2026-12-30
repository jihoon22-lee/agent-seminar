"""V2-11 검증: ctx.tool.transform(reg.add)으로 등록한 team_oncall 도구의 직접 노출 및 실행 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OpenCodeV2Sandbox("v2-11") as sb:
    proc, _, llm = sb.run_scripted(
        [("tool", "team_oncall", {"service": "payment"}), "ONCALL-DONE"],
        "payment 온콜 담당자 알려줘",
        HERE,
    )
    check("opencode run 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    reqs = llm.main_requests()
    tools = llm.tool_names(reqs[0]) if reqs else []
    check("team_oncall 도구가 모델 도구 목록에 직접 노출됨(codemode:false)", "team_oncall" in tools, str(tools))
    results = llm.tool_results()
    check("team_oncall('payment') 실행 결과(@park-pay, #inc-payment) 수신",
          any("@park-pay" in r and "#inc-payment" in r for r in results),
          str(results))

finish()
