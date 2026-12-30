"""OMP-12 검증: before_agent_start 동적 컨텍스트 주입과 tool_result 시크릿 마스킹 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OmpSandbox("omp-12") as sb:
    proc, _, llm = sb.run_scripted(
        [("tool", "read", {"path": str(HERE / "sample.log")}), "DONE"],
        "sample.log 확인해줘",
        HERE,
        extra_args=["-e", str(HERE / "ctx-redact.ts")],
        extra_env={"OMP_DEMO_CLUSTER": "prod-apne2"},
    )
    check("omp -e ctx-redact.ts 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    all_sent = llm.all_text()
    check("before_agent_start가 [OMP-RUNTIME-CTX] cluster=prod-apne2를 주입함",
          "[OMP-RUNTIME-CTX] cluster=prod-apne2" in all_sent)
    results = llm.tool_results()
    check("API 키가 [OMP-REDACTED-KEY]로 치환됨", any("[OMP-REDACTED-KEY]" in r for r in results), str(results))
    check("Bearer JWT가 Bearer [OMP-REDACTED-JWT]로 치환됨", any("Bearer [OMP-REDACTED-JWT]" in r for r in results), str(results))
    check("일반 로그(healthcheck ok)는 보존되고 원본 비밀값은 어디에도 유출되지 않음",
          any("healthcheck ok" in r for r in results)
          and "sk-live-5566778899ABCDEF" not in all_sent
          and "OMP_SECRET_JWT_PAYLOAD" not in all_sent)

finish()
