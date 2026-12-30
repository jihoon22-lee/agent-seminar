"""OMP-06 검증: omp agents unpack 번들 에이전트 5종 추출 및 커스텀 .omp/agents/auditor.md 반영 확인."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OmpSandbox("omp-06") as sb:
    out_dir = sb.root / "unpacked"
    proc = sb.omp(["agents", "unpack", "--dir", str(out_dir), "--json"], HERE)
    check("omp agents unpack --json 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    data = json.loads(proc.stdout)
    written_names = {pathlib.Path(p).stem for p in data.get("written", [])}
    check("번들 서브에이전트 5종(reviewer, scout, security-reviewer, sonic, task) 추출됨",
          {"reviewer", "scout", "security-reviewer", "sonic", "task"} <= written_names,
          str(written_names))
    check("추출된 scout.md 파일에 실제 마크다운 프론트매터 존재",
          (out_dir / "scout.md").exists() and "---" in (out_dir / "scout.md").read_text(encoding="utf-8"))

    # task 도구 프롬프트에 커스텀 auditor 에이전트가 노출되는지 확인
    task_prompt = sb.render_system(HERE, ["--tool", "task"])
    check("omp render-system --tool task에 커스텀 에이전트 auditor가 노출됨",
          "auditor" in task_prompt,
          task_prompt[:400])

finish()
