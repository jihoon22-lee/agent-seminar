"""OMP-03 검증: .omp/rules/ TTSR 룰 등록(ttsr list) 및 bash/edit 패턴 매칭 단위 테스트(ttsr test)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OmpSandbox("omp-03") as sb:
    rules = sb.ttsr_list(HERE)
    names = {r.get("name") for r in rules}
    check("프로젝트 TTSR 룰 2종(no-force-push, no-any-ts) 로드됨",
          {"no-force-push", "no-any-ts"} <= names,
          str(sorted(names)[:10]))
    check("OMP 기본 내장(builtin-defaults) TTSR 룰도 함께 활성화됨",
          any(r.get("provider") == "builtin-defaults" for r in rules))

    # 1. git push --force 트리거 vs --force-with-lease 미트리거
    hit_force = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "bash", "git push origin main --force"])
    check("bash 'git push --force' -> no-force-push 트리거",
          any(t.get("name") == "no-force-push" for t in hit_force.get("triggered", [])),
          str(hit_force.get("triggered")))

    safe_lease = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "bash", "git push origin main --force-with-lease"])
    check("bash '--force-with-lease' -> no-force-push 미트리거 (안전 허용)",
          all(t.get("name") != "no-force-push" for t in safe_lease.get("triggered", [])),
          str(safe_lease.get("triggered")))

    # 2. edit(*.ts) 파일 스코프 확인 (.ts는 트리거, .py는 미트리거)
    hit_ts = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "src/app.ts", "const x: any = 1;"])
    check("edit src/app.ts ': any' -> no-any-ts 트리거",
          any(t.get("name") == "no-any-ts" for t in hit_ts.get("triggered", [])),
          str(hit_ts.get("triggered")))

    miss_py = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "src/app.py", "x: any = 1"])
    check("edit src/app.py -> *.ts 스코프 외이므로 no-any-ts 미트리거",
          all(t.get("name") != "no-any-ts" for t in miss_py.get("triggered", [])),
          str(miss_py.get("triggered")))

finish()
