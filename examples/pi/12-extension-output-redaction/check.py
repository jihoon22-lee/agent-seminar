"""PI-12 검증: tool_result 훅으로 sample.log의 API 키·Bearer 토큰을 모델 전달 전 마스킹 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with PiSandbox("pi-12") as sb:
    proc, _, llm = sb.run_scripted(
        [("tool", "read", {"path": str(HERE / "sample.log")}), "DONE"],
        "sample.log 확인해줘",
        HERE,
        approve=True,
    )
    check("pi 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    results = llm.tool_results()
    check("API 키가 [PI-REDACTED-KEY]로 치환됨", any("[PI-REDACTED-KEY]" in r for r in results), str(results))
    check("Bearer 토큰이 Bearer [PI-REDACTED-JWT]로 치환됨", any("Bearer [PI-REDACTED-JWT]" in r for r in results), str(results))
    check("일반 로그(retry succeeded)는 그대로 유지됨", any("retry succeeded" in r for r in results))
    all_sent = llm.all_text()
    check("원본 비밀값(sk-live-..., PI_SECRET_JWT_PAYLOAD)이 모델 요청 본문 어디에도 없음",
          "sk-live-1122334455ABCDEF" not in all_sent and "PI_SECRET_JWT_PAYLOAD" not in all_sent)

finish()
