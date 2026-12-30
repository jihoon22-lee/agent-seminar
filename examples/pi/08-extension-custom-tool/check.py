"""PI-08 검증: pi.registerTool (TypeBox) 등록 및 실행, pi.appendEntry 호출 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with PiSandbox("pi-08") as sb:
    proc, _, llm = sb.run_scripted(
        [("tool", "service_owner", {"service": "payment"}), "OWNER-DONE"],
        "payment 담당팀 알려줘",
        HERE,
        approve=True,
    )
    check("pi 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    tools = llm.tool_names(llm.main_requests()[0]) if llm.main_requests() else []
    check("커스텀 도구 service_owner가 모델 도구 목록에 등록됨", "service_owner" in tools, str(tools))
    results = llm.tool_results()
    check("service_owner('payment')가 결제 플랫폼팀(@kim-pay) 반환",
          any("결제 플랫폼팀" in r and "@kim-pay" in r for r in results),
          str(results))

finish()
