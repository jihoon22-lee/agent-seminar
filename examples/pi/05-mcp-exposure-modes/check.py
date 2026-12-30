"""PI-05 검증: mcp.json의 4가지 exposure(direct/codemode/deferred/hidden) 및 pi mcp list --json 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with PiSandbox("pi-05") as sb:
    # 1. 전역 mcp.json을 통한 pi mcp list --json CLI 상태 검증
    sb.write_global_mcp({
        "mcpServers": {
            "catalog_cli": {
                "command": sys.executable,
                "args": [str(HERE / "catalog_mcp.py")],
                "exposure": "codemode",
                "toolExposure": {"search": "direct", "delete_*": "hidden"},
            }
        }
    })
    listed = sb.mcp_list(HERE)
    srv = next((s for s in listed.get("servers", []) if s.get("name") == "catalog_cli"), None)
    check("pi mcp list --json으로 catalog_cli connected 확인",
          srv is not None and srv.get("state") == "connected",
          str(listed))

    # 2. 프로젝트 .pi/mcp.json의 4가지 exposure 혼합 검증 (전역 비우기)
    (sb.agent_dir / "mcp.json").unlink(missing_ok=True)
    proc, _, llm = sb.run_scripted(
        [("tool", "mcp__catalog__search", {"q": "SVC-010"}), "DONE"],
        "SVC-010 검색",
        HERE,
        approve=True,
    )
    check("프로젝트 .pi/mcp.json 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    tools = llm.tool_names(llm.main_requests()[0]) if llm.main_requests() else []
    check("direct 도구(mcp__catalog__search)만 모델 도구 목록에 직접 선언됨",
          "mcp__catalog__search" in tools
          and "mcp__catalog__list_all" not in tools
          and "mcp__catalog__get_item" not in tools
          and "mcp__catalog__delete_item" not in tools,
          str(tools))
    check("deferred/codemode 도구 존재로 tool_search와 codemode가 자동 활성화됨",
          "tool_search" in tools and "codemode" in tools,
          str(tools))
    check("direct 도구 호출 결과(SVC-010) 수신 확인",
          any("SVC-010" in r for r in llm.tool_results()),
          str(llm.tool_results()))

finish()
