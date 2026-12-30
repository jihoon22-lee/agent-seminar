"""PI-09 검증: Pi Package 매니페스트 로드 및 !extensions/legacy.ts 필터링 확인."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with PiSandbox("pi-09") as sb:
    proc, _, llm = sb.run_scripted(
        [("tool", "kit_ping", {}), "PKG-DONE"],
        "/standup",
        HERE,
        approve=True,
    )
    check("Pi Package 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    reqs = llm.main_requests()
    tools = llm.tool_names(reqs[0]) if reqs else []
    req0 = json.dumps(reqs[0], ensure_ascii=False) if reqs else ""
    check("허용된 확장 도구 kit_ping 로드됨", "kit_ping" in tools, str(tools))
    check("!extensions/legacy.ts 필터로 kit_legacy는 제외됨", "kit_legacy" not in tools, str(tools))
    check("번들된 스킬(kit-runbook)이 시스템 프롬프트에 포함됨", "kit-runbook" in req0)
    check("번들된 프롬프트 템플릿(/standup -> [STANDUP-KIT])이 확장됨", "[STANDUP-KIT]" in req0)
    check("kit_ping 도구 호출 결과(KIT-ACTIVE-OK) 확인", any("KIT-ACTIVE-OK" in r for r in llm.tool_results()))

finish()
