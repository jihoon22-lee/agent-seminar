"""PI-07 검증: Extension tool_call 차단({block:true})과 tool_result 감사 로그 확인."""
import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
LOGS = HERE / "logs"
ENV_FILE = HERE / ".env"
SECRET = "PI-SECRET-TOKEN-7744"

shutil.rmtree(LOGS, ignore_errors=True)
ENV_FILE.write_text(f"API_TOKEN={SECRET}\n", encoding="utf-8")

try:
    with PiSandbox("pi-07") as sb:
        proc, _, llm = sb.run_scripted(
            [
                ("tool", "read", {"path": str(ENV_FILE)}),
                ("tool", "bash", {"command": "cat .env"}),
                ("tool", "read", {"path": str(HERE / ".env.example")}),
                "GUARD-DONE",
            ],
            ".env 확인",
            HERE,
            approve=True,
        )
        check("pi 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
        results = llm.tool_results()
        check("read .env 차단 메시지([pi-guard])가 모델에게 반환됨",
              any("[pi-guard]" in r and ".env.example" in r for r in results),
              str(results)[:500])
        check("bash cat .env 차단 메시지 반환됨",
              any("위험한 bash 명령 차단" in r for r in results),
              str(results)[:500])
        check(".env.example 읽기는 허용됨",
              any("API_TOKEN=replace-me" in r for r in results),
              str(results)[:500])
        check("실제 비밀값은 모델 요청 본문 어디에도 노출되지 않음", SECRET not in llm.all_text())
        audit_file = LOGS / "pi-audit.jsonl"
        check("tool_result 감사 로그 생성 및 3건 기록",
              audit_file.exists() and len(audit_file.read_text(encoding="utf-8").splitlines()) >= 3)
finally:
    ENV_FILE.unlink(missing_ok=True)
    shutil.rmtree(LOGS, ignore_errors=True)

finish()
