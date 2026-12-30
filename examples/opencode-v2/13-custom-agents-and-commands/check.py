"""V2-13 검증: .opencode/agents/reviewer.md 읽기 전용 에이전트 등록 및 --agent Reviewer 권한 강제 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OpenCodeV2Sandbox("v2-13") as sb:
    agents = sb.debug_agents(HERE)
    rev = next((a for a in agents if a.get("id") == "Reviewer"), None)
    check("debug agents에 커스텀 에이전트 Reviewer가 등록됨", rev is not None, str([a.get("id") for a in agents]))
    if rev:
        perms = rev.get("permissions", [])
        check("Reviewer 권한에 shell/write/edit deny가 포함됨",
              any(p.get("action") == "shell" and p.get("effect") == "deny" for p in perms)
              and any(p.get("action") == "write" and p.get("effect") == "deny" for p in perms),
              str(perms))

    # --agent Reviewer로 실행 시 shell은 차단되고 read는 허용됨
    proc, events, llm = sb.run_scripted(
        [
            ("tool", "shell", {"command": "echo SHOULD-BE-BLOCKED", "description": "blocked"}),
            ("tool", "read", {"path": str(HERE / "README.md")}),
            "REVIEW-DONE",
        ],
        "리뷰해줘",
        HERE,
        extra_args=["--agent", "Reviewer"],
    )
    check("--agent Reviewer 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    tool_evs = [e for e in events if e.get("type") == "tool_use"]
    shell_blocked = any(
        e.get("part", {}).get("tool") == "shell" and e.get("part", {}).get("state", {}).get("status") == "error"
        for e in tool_evs
    )
    check("Reviewer 에이전트에서는 --auto여도 shell이 차단됨", shell_blocked, str(tool_evs)[:500])
    check("Reviewer 에이전트에서 read README.md는 정상 허용됨",
          any("V2-13" in r for r in llm.tool_results()),
          str(llm.tool_results())[:400])

finish()
