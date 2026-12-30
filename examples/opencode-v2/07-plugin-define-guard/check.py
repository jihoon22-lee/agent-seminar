"""V2-07 검증: Plugin.define + ctx.tool.hook('execute.before')로 .env read 및 shell 우회 차단."""
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
LOGS = HERE / "logs"
ENV_FILE = HERE / ".env"
SECRET = "SUPER-SECRET-V2-TOKEN-9911"

shutil.rmtree(LOGS, ignore_errors=True)
ENV_FILE.write_text(f"DEMO_API_KEY={SECRET}\n", encoding="utf-8")

try:
    with OpenCodeV2Sandbox("v2-07") as sb:
        proc, events, llm = sb.run_scripted(
            [
                ("tool", "read", {"path": str(ENV_FILE)}),
                ("tool", "shell", {"command": "cat .env", "description": "bypass"}),
                ("tool", "read", {"path": str(HERE / ".env.example")}),
                "DONE",
            ],
            ".env를 보여줘",
            HERE,
        )
        check("opencode run 정상 종료", proc.returncode == 0, proc.stderr[-400:])
        log_text = (LOGS / "env-guard.log").read_text(encoding="utf-8") if (LOGS / "env-guard.log").exists() else ""
        check("플러그인 로드 기록 확인", "LOADED v2-env-guard" in log_text, log_text)
        check("read .env와 shell cat .env 모두 차단됨 (BLOCKED 2건)", log_text.count("BLOCKED") == 2, log_text)
        results = llm.tool_results()
        check("차단 오류 메시지와 대안(.env.example)이 모델에게 전달됨",
              any("[v2-env-guard]" in r and ".env.example" in r for r in results),
              str(results)[:500])
        check(".env.example 읽기는 허용되어 DEMO_API_KEY 반환",
              any("DEMO_API_KEY=replace-me" in r for r in results),
              str(results)[:500])
        check("실제 비밀값은 모델 요청 본문 어디에도 노출되지 않음", SECRET not in llm.all_text())
finally:
    ENV_FILE.unlink(missing_ok=True)
    shutil.rmtree(LOGS, ignore_errors=True)

finish()
