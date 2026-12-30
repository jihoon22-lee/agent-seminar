"""OMP-04 검증: agents 스코프별 TTSR 평가(--agent scout vs main)와 omp ttsr scan 코드 스캔 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OmpSandbox("omp-04") as sb:
    # 1. scout 에이전트에서만 트리거, main에서는 미트리거
    hit_scout = sb.ttsr_test(HERE, ["--agent", "scout", "--source", "tool", "--tool", "bash", "kubectl apply -f prod.yaml"])
    check("--agent scout -> scout-readonly 트리거됨",
          any(t.get("name") == "scout-readonly" for t in hit_scout.get("triggered", [])),
          str(hit_scout.get("triggered")))

    miss_main = sb.ttsr_test(HERE, ["--agent", "main", "--source", "tool", "--tool", "bash", "kubectl apply -f prod.yaml"])
    check("--agent main -> agents:[scout] 스코프 밖이므로 미트리거",
          all(t.get("name") != "scout-readonly" for t in miss_main.get("triggered", [])),
          str(miss_main.get("triggered")))

    # 2. omp ttsr scan으로 sample-src/ 스캔
    scan = sb.ttsr_scan(HERE, ["-r", str(HERE / ".omp/rules/no-hardcoded-secret.md"), str(HERE / "sample-src")])
    scan_str = str(scan)
    check("omp ttsr scan이 sample-src/bad.ts 위반을 탐지함", "bad.ts" in scan_str, scan_str[:500])
    check("sample-src/good.ts는 위반으로 보고되지 않음", "good.ts" not in scan_str, scan_str[:500])

finish()
