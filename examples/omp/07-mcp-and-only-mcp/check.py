"""OMP-07 검증: .omp/mcp.json 로드 확인 및 --only-mcp alpha 필터링 확인."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OmpSandbox("omp-07") as sb:
    prompts = sb.render_system(HERE, ["--tool-prompts"])
    check("기본 render-system --tool-prompts에 alpha와 beta MCP 도구가 모두 로드됨",
          "mcp__alpha_ping" in prompts and "mcp__beta_ping" in prompts,
          prompts[:500])

    # --only-mcp alpha로 실행하면 alpha만 로드되고 beta는 제외됨
    proc, _, llm = sb.run_scripted(["ONLY-ALPHA"], "hi", HERE, extra_args=["--only-mcp", "alpha"])
    check("--only-mcp alpha 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    main_reqs = llm.main_requests()
    req_str = json.dumps(main_reqs[0], ensure_ascii=False) if main_reqs else ""
    check("--only-mcp alpha 적용 시 alpha 도구만 포함되고 beta는 제외됨",
          "alpha" in req_str and "mcp__beta_ping" not in req_str,
          f"alpha={'alpha' in req_str}, beta={'mcp__beta_ping' in req_str}")

finish()
