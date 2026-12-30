"""PI-02 검증: models.json 커스텀 프로바이더 연결과 --mode json JSONL 이벤트 구조 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with PiSandbox("pi-02") as sb:
    proc, events, llm = sb.run_scripted(["HELLO-PI-JSON"], "ping", HERE, approve=False)
    check("pi -p --mode json 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    types = [e.get("type") for e in events]
    check("session / agent_start / turn_start / agent_end 이벤트 포함",
          {"session", "agent_start", "turn_start", "agent_end"} <= set(types),
          str(types[:12]))
    assistant_msgs = [
        e.get("message", {})
        for e in events
        if e.get("type") == "message_end" and e.get("message", {}).get("role") == "assistant"
    ]
    check("assistant message_end에 응답 텍스트와 provider/model 메타데이터 포함",
          any("HELLO-PI-JSON" in str(m) and m.get("provider") == "fake" for m in assistant_msgs),
          str(assistant_msgs)[:400])

finish()
