"""OMP-01 검증: config.yml 프로젝트 계층, --config 오버레이, 격리된 config path 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OmpSandbox("omp-01", config_yml="tui:\n  motion: full\n") as sb:
    path_proc = sb.omp(["config", "path"], HERE)
    check("omp config path가 격리된 임시 agent 디렉터리를 가리킴",
          path_proc.returncode == 0 and str(sb.agent_dir) in path_proc.stdout,
          path_proc.stdout)

    proj_cfg = sb.config_list(HERE, ["--scope", "project"])
    check("--scope project로 .omp/config.yml의 tui.motion=reduced 확인",
          proj_cfg.get("tui.motion", {}).get("value") == "reduced",
          str(proj_cfg))

    merged = sb.config_list(HERE)
    check("병합된 설정에서 프로젝트 층(reduced)이 전역 층(full)을 덮어씀",
          merged.get("tui.motion", {}).get("value") == "reduced",
          str(merged.get("tui.motion")))

    overlaid = sb.config_list(HERE, ["--config", str(HERE / "overlay.yml")])
    check("--config overlay.yml이 최우선으로 tui.motion=none 적용",
          overlaid.get("tui.motion", {}).get("value") == "none",
          str(overlaid.get("tui.motion")))

finish()
