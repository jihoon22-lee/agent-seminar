"""V2-02 검증: 설정 계층(global/OPENCODE_CONFIG/project) 및 permissions deny 강제 적용 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OpenCodeV2Sandbox("v2-02", global_config={"$schema": "https://opencode.ai/config.json"}) as sb:
    sources = sb.debug_config(HERE, extra_env={"OPENCODE_CONFIG": str(HERE / "team-overlay.jsonc")})
    paths = [str(s.get("path", "")) for s in sources]
    check("debug config가 전역/OPENCODE_CONFIG/프로젝트 소스를 모두 나열",
          any("team-overlay.jsonc" in p for p in paths) and any("opencode.jsonc" in p for p in paths),
          str(paths))

    agents = sb.debug_agents(HERE)
    build = next((a for a in agents if a.get("id") == "build"), None)
    check("debug agents에 기본 build 에이전트가 존재", build is not None)
    if build:
        perms = build.get("permissions", [])
        check("build 에이전트 기본 정책에 *.env ask 및 *.env.example allow 포함",
              any(p.get("resource") == "*.env" and p.get("effect") == "ask" for p in perms)
              and any(p.get("resource") == "*.env.example" and p.get("effect") == "allow" for p in perms),
              str(perms[:8]))

    # FakeLLM으로 deny된 shell 명령(git push)과 허용된 명령(echo ok)을 실행
    proc, events, llm = sb.run_scripted(
        [
            ("tool", "shell", {"command": "git push origin main", "description": "push"}),
            ("tool", "shell", {"command": "echo ALLOWED-CMD", "description": "safe"}),
            "DONE",
        ],
        "run commands",
        HERE,
    )
    check("opencode run 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    tool_events = [e for e in events if e.get("type") == "tool_use"]
    denied_ev = [e for e in tool_events if e.get("part", {}).get("state", {}).get("status") == "error"]
    ok_ev = [e for e in tool_events if "ALLOWED-CMD" in str(e.get("part", {}).get("state", {}).get("output", ""))]
    check("deny 규칙(git push*)은 --auto에서도 차단(status:error)", len(denied_ev) >= 1, str(tool_events)[:600])
    check("허용된 shell 명령(echo ALLOWED-CMD)은 정상 실행", len(ok_ev) >= 1, str(tool_events)[:600])

finish()
