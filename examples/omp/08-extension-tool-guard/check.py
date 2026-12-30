"""OMP-08 검증: -e guard.ts ExtensionAPI로 .env read 차단 + .env.example 허용 + 감사 로그 기록 확인."""
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
LOGS = HERE / "logs"
ENV_FILE = HERE / ".env"
SECRET = "OMP-SECRET-VALUE-5588"

shutil.rmtree(LOGS, ignore_errors=True)
ENV_FILE.write_text(f"OMP_DEMO_KEY={SECRET}\n", encoding="utf-8")

try:
    with OmpSandbox("omp-08") as sb:
        proc, _, llm = sb.run_scripted(
            [
                ("tool", "read", {"path": str(ENV_FILE)}),
                ("tool", "read", {"path": str(HERE / ".env.example")}),
                "OMP-GUARD-DONE",
            ],
            ".env 확인",
            HERE,
            extra_args=["-e", str(HERE / "guard.ts")],
        )
        check("omp -e guard.ts 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
        results = llm.tool_results()
        check(".env 읽기 차단 메시지([omp-guard])가 모델에게 전달됨",
              any("[omp-guard]" in r and ".env.example" in r for r in results),
              str(results)[:500])
        check(".env.example 읽기는 허용됨",
              any("OMP_DEMO_KEY=replace-me" in r for r in results),
              str(results)[:500])
        check("비밀값은 모델 요청 본문 어디에도 노출되지 않음", SECRET not in llm.all_text())
        audit = LOGS / "omp-audit.jsonl"
        check("logs/omp-audit.jsonl에 차단/실행 로그 기록됨",
              audit.exists() and "blocked" in audit.read_text(encoding="utf-8") and "executed" in audit.read_text(encoding="utf-8"))
finally:
    ENV_FILE.unlink(missing_ok=True)
    shutil.rmtree(LOGS, ignore_errors=True)

finish()
