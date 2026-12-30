"""PI-03 검증: .pi/prompts/review.md의 기본값(${1:-...}) 및 따옴표 인자 치환 확인."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with PiSandbox("pi-03") as sb:
    # 1. 인자 없이 호출 -> 기본값 적용
    proc1, _, llm1 = sb.run_scripted(["OK1"], "/review", HERE, approve=True)
    check("/review (인자 없음) 정상 종료", proc1.returncode == 0, proc1.stderr[-400:])
    req1 = json.dumps(llm1.main_requests()[0], ensure_ascii=False) if llm1.main_requests() else ""
    check("기본값(${1:-정확성, 보안, 오류 처리}) 확장 확인",
          "핵심 관점: 정확성, 보안, 오류 처리" in req1 and "[REVIEW-TEMPLATE-OK]" in req1,
          req1[-400:])

    # 2. 따옴표 인자 + 추가 인자
    proc2, _, llm2 = sb.run_scripted(["OK2"], '/review "race condition" SQL 인젝션', HERE, approve=True)
    check('/review "race condition" ... 정상 종료', proc2.returncode == 0, proc2.stderr[-400:])
    req2 = json.dumps(llm2.main_requests()[0], ensure_ascii=False) if llm2.main_requests() else ""
    check("따옴표 인자($1)와 나머지 인자(${@:2}) 분리 확장 확인",
          "핵심 관점: race condition" in req2 and "추가 지시: SQL 인젝션" in req2,
          req2[-400:])

finish()
