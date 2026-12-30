"""PI-11 검증: before_agent_start 동적 시스템 프롬프트 주입과 input 이벤트 transform 확인."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with PiSandbox("pi-11") as sb:
    proc, _, llm = sb.run_scripted(
        ["QUICK-OK"],
        "?quick 커넥션 풀링",
        HERE,
        approve=True,
        extra_env={"SEMINAR_ENV": "staging-kr"},
    )
    check("pi 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    req0 = json.dumps(llm.main_requests()[0], ensure_ascii=False) if llm.main_requests() else ""
    check("before_agent_start가 [RUNTIME-CONTEXT] env=staging-kr를 시스템 프롬프트에 주입함",
          "[RUNTIME-CONTEXT] env=staging-kr" in req0,
          req0[:500])
    check("input 훅이 '?quick 커넥션 풀링'을 [QUICK-MODE] 프롬프트로 변환함",
          "[QUICK-MODE] 다음 주제를 핵심 3줄로만 답하세요: 커넥션 풀링" in req0,
          req0[-500:])

finish()
