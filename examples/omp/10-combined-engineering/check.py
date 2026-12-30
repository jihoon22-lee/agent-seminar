"""OMP-10 검증: config.yml + TTSR + Skill + MCP + Extension 통합 셋업의 각 층이 모두 정상 작동하는지 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OmpSandbox("omp-10") as sb:
    # 1. config.yml 프로젝트 층 반영
    proj_cfg = sb.config_list(HERE, ["--scope", "project"])
    check("1) .omp/config.yml tui.motion=reduced 로드됨",
          proj_cfg.get("tui.motion", {}).get("value") == "reduced",
          str(proj_cfg))

    # 2. TTSR 룰 트리거 확인
    hit = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "bash", "psql -c 'DROP TABLE users;'"])
    check("2) TTSR no-db-drop 룰이 DROP TABLE 명령을 감지함",
          any(t.get("name") == "no-db-drop" for t in hit.get("triggered", [])),
          str(hit.get("triggered")))

    # 3. Skill + MCP가 render-system에 모두 반영됨
    rs = sb.render_system(HERE, ["-p"])
    check("3) db-migration-guide 스킬이 시스템 프롬프트에 등록됨", "db-migration-guide" in rs)
    tp = sb.render_system(HERE, ["--tool-prompts"])
    check("4) metrics MCP 도구가 도구 프롬프트에 등록됨", "mcp__metrics_ping" in tp)

    # 4. Extension 가드와 함께 실행
    ext_path = HERE.parent / "08-extension-tool-guard" / "guard.ts"
    proc, _, llm = sb.run_scripted(
        [("tool", "read", {"path": str(HERE / ".env")}), "COMBINED-OMP-OK"],
        "종합 점검",
        HERE,
        extra_args=["-e", str(ext_path)],
    )
    check("5) Extension 가드가 .env 읽기를 차단하고 정상 종료",
          proc.returncode == 0 and any("[omp-guard]" in r for r in llm.tool_results()),
          str(llm.tool_results()))

finish()
