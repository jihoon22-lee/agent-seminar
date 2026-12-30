"""V2-12 검증: execute.after로 로그 파일 안의 API 키와 Bearer 토큰을 모델 전달 전 마스킹 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OpenCodeV2Sandbox("v2-12") as sb:
    proc, _, llm = sb.run_scripted(
        [("tool", "read", {"path": str(HERE / "sample-app.log")}), "REDACT-DONE"],
        "sample-app.log 오류 원인 확인해줘",
        HERE,
    )
    check("opencode run 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    results = llm.tool_results()
    check("API 키가 [REDACTED-API-KEY]로 치환되어 전달됨",
          any("[REDACTED-API-KEY]" in r for r in results),
          str(results))
    check("Bearer 토큰이 Bearer [REDACTED-TOKEN]으로 치환됨",
          any("Bearer [REDACTED-TOKEN]" in r for r in results),
          str(results))
    check("일반 로그 내용(fallback route succeeded)은 손상 없이 유지됨",
          any("fallback route succeeded" in r for r in results))
    all_sent = llm.all_text()
    check("원본 비밀값(sk-live-..., FAKE_JWT_PAYLOAD)이 모델 요청 본문 어디에도 없음",
          "sk-live-9876543210ABCDEF" not in all_sent and "FAKE_JWT_PAYLOAD" not in all_sent)

finish()
