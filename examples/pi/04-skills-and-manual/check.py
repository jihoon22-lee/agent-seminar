"""PI-04 검증: .pi/skills + .agents/skills 탐지, disable-model-invocation:true 숨김, /skill:name 명시 로드 확인."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with PiSandbox("pi-04") as sb:
    # 1. 일반 질문: commit-style과 shared-checklist는 노출, deploy-check(disable-model-invocation:true)는 숨김
    proc1, _, llm1 = sb.run_scripted(["OK1"], "안녕", HERE, approve=True)
    check("일반 실행 정상 종료", proc1.returncode == 0, proc1.stderr[-400:])
    req1 = json.dumps(llm1.main_requests()[0], ensure_ascii=False) if llm1.main_requests() else ""
    check(".pi/skills/commit-style이 시스템 프롬프트 목록에 포함", "commit-style" in req1)
    check(".agents/skills/shared-checklist가 시스템 프롬프트 목록에 포함", "shared-checklist" in req1)
    check("점진적 공개: commit-style 본문 마커는 자동 포함되지 않음", "[COMMIT-STYLE-LOADED]" not in req1)
    check("disable-model-invocation: true 스킬(deploy-check)은 모델 자동 목록에서 숨겨짐", "deploy-check" not in req1)

    # 2. /skill:deploy-check 명시 호출 시 본문 전체가 확장되어 모델에 전달
    proc2, _, llm2 = sb.run_scripted(["OK2"], "/skill:deploy-check payment 서비스 배포 점검", HERE, approve=True)
    check("/skill:deploy-check 실행 정상 종료", proc2.returncode == 0, proc2.stderr[-400:])
    req2 = json.dumps(llm2.main_requests()[0], ensure_ascii=False) if llm2.main_requests() else ""
    check("/skill:deploy-check 호출 시 본문([DEPLOY-MANUAL-ONLY])과 인자(payment)가 함께 전달됨",
          "[DEPLOY-MANUAL-ONLY]" in req2 and "payment 서비스 배포 점검" in req2,
          req2[-500:])

finish()
