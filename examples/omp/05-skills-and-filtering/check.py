"""OMP-05 검증: .omp/skills + .agents/skills 탐지, --no-skills 및 --skills 필터링 확인."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OmpSandbox("omp-05") as sb:
    rs_all = sb.render_system(HERE, ["-p"])
    check("render-system에 .omp/skills의 release-flow, docker-audit 포함",
          "release-flow" in rs_all and "docker-audit" in rs_all)
    check("render-system에 공용 .agents/skills의 shared-guide 포함",
          "shared-guide" in rs_all)

    rs_none = sb.render_system(HERE, ["-p", "--no-skills"])
    check("--no-skills 지정 시 모든 스킬 목록이 제외됨",
          "release-flow" not in rs_none and "docker-audit" not in rs_none)

    # 런타임 --skills 글롭 필터링 확인 (release-*만 남기고 docker-audit 제외)
    proc, _, llm = sb.run_scripted(["FILTERED"], "hi", HERE, extra_args=["--skills", "release-*"])
    check("--skills release-* 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    main_reqs = llm.main_requests()
    req_str = json.dumps(main_reqs[0], ensure_ascii=False) if main_reqs else ""
    check("--skills release-* 적용 시 release-flow는 유지되고 docker-audit는 제외됨",
          "release-flow" in req_str and "docker-audit" not in req_str,
          f"release={'release-flow' in req_str}, docker={'docker-audit' in req_str}")

finish()
