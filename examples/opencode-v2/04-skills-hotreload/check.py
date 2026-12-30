"""V2-04 검증: .opencode/skills 및 .agents/skills 점진적 공개와 skill 도구 본문 로드 확인."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OpenCodeV2Sandbox("v2-04") as sb:
    proc, events, llm = sb.run_scripted(
        [
            ("tool", "skill", {"id": "release-checklist"}),
            "SKILL-LOADED",
        ],
        "릴리스 점검해줘",
        HERE,
    )
    check("opencode run 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    reqs = llm.main_requests()
    check("메인 모델 요청이 2회 이상 발생(초기 + skill 결과 전달)", len(reqs) >= 2, f"reqs={len(reqs)}")
    if reqs:
        req0_str = json.dumps(reqs[0], ensure_ascii=False)
        check("초기 요청에 .opencode/skills의 release-checklist 메타데이터 포함", "release-checklist" in req0_str)
        check("초기 요청에 .agents/skills의 cross-harness-note 메타데이터 포함", "cross-harness-note" in req0_str)
        check("점진적 공개: 초기 요청에는 본문 마커([RELEASE-CHECK-OK])가 들어가지 않음", "[RELEASE-CHECK-OK]" not in req0_str)
    results = llm.tool_results()
    check("skill 도구 호출 후 본문([RELEASE-CHECK-OK])이 모델에게 전달됨",
          any("[RELEASE-CHECK-OK]" in r for r in results),
          str(results)[:400])

finish()
