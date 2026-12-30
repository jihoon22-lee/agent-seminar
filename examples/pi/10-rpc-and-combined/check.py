"""PI-10 검증: pi --mode rpc JSONL 프로토콜(get_state, get_commands) 및 조합 실행 확인."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
PKG_DIR = HERE.parent / "09-pi-package-bundle"

with PiSandbox("pi-10") as sb, FakeLLM(["RPC-OK"]) as llm:
    sb.write_models(llm.pi_models_json())
    rpc_cmds = "\n".join([
        json.dumps({"id": "req-state", "type": "get_state"}),
        json.dumps({"id": "req-cmds", "type": "get_commands"}),
    ]) + "\n"

    proc = sb.pi(
        [
            "--agent-dir", str(sb.agent_dir),
            "--no-session",
            "--offline",
            "--approve",
            "--mode", "rpc",
            "--model", "fake/echo",
        ],
        PKG_DIR,
        stdin_text=rpc_cmds,
    )
    check("pi --mode rpc 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    responses = [json.loads(line) for line in proc.stdout.splitlines() if line.strip().startswith("{")]
    by_id = {r.get("id"): r for r in responses if r.get("type") == "response"}

    state_res = by_id.get("req-state", {})
    check("RPC get_state 성공 및 모델(fake/echo) 확인",
          state_res.get("success") is True and state_res.get("data", {}).get("model", {}).get("id") == "echo",
          str(state_res)[:400])

    cmds_res = by_id.get("req-cmds", {})
    cmd_names = [c.get("name") for c in cmds_res.get("data", {}).get("commands", [])]
    check("RPC get_commands에 패키지 프롬프트(standup)와 스킬(skill:kit-runbook)이 노출됨",
          cmds_res.get("success") is True and "standup" in cmd_names and any("kit-runbook" in str(n) for n in cmd_names),
          str(cmd_names))

finish()
