"""OMP-18 검증: 상태 유지형 eval(Python + Bun JS) 커널, 오류 복구, 선택적 reset, omp read CLI 검사."""
import json
import pathlib
import shutil
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"

with OmpSandbox("omp-18") as sb:
    # 1. 프로젝트 설정 확인
    cfg = sb.config_list(HERE)
    check(
        "1) .omp/config.yml에서 eval.py=true, eval.js=true, browser.enabled=false 로드됨",
        cfg.get("eval.py", {}).get("value") is True
        and cfg.get("eval.js", {}).get("value") is True
        and cfg.get("browser.enabled", {}).get("value") is False,
        f"py={cfg.get('eval.py')} js={cfg.get('eval.js')} browser={cfg.get('browser.enabled')}",
    )

    # 격리 워크스페이스에 픽스처와 설정 복사
    ws = sb.root / "workspace"
    shutil.copytree(FIXTURES, ws)
    (ws / ".omp").mkdir()
    shutil.copy2(HERE / ".omp" / "config.yml", ws / ".omp" / "config.yml")

    # 2~9. 단일 세션 멀티 턴에서 Python + Bun JS 셀 상태 영속성, 오류 복구, 선택적 reset 검증
    py_turn1 = """\
import csv
with open("metrics.csv", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
totals = {"count": len(rows), "sum_ms": sum(int(r["latency_ms"]) for r in rows)}
def record_sample(ms: int) -> dict:
    totals["count"] += 1
    totals["sum_ms"] += ms
    return dict(totals)
print("PY_INIT", totals["count"], totals["sum_ms"])
"""
    py_turn2 = """\
updated = record_sample(50)
print("PY_MUTATED", updated["count"], updated["sum_ms"])
"""
    py_turn3_err = "1 / 0"
    py_turn4_recover = """\
after_err = record_sample(25)
print("PY_RECOVERED", after_err["count"], after_err["sum_ms"])
"""
    js_turn1 = """\
const orders = await Bun.file("orders.json").json();
var paidOrders = orders.filter(o => o.status === "paid");
globalThis.jsLedger = {
  paidCount: paidOrders.length,
  paidTotal: paidOrders.reduce((acc, o) => acc + o.amount, 0),
};
console.log("JS_INIT", JSON.stringify(globalThis.jsLedger));
"""
    js_turn2 = """\
globalThis.jsLedger.paidCount += 1;
globalThis.jsLedger.paidTotal += 100;
console.log("JS_MUTATED", JSON.stringify(globalThis.jsLedger));
"""
    js_turn3_err = 'throw new Error("synthetic-js-failure");'
    js_turn4_recover = 'console.log("JS_RECOVERED", JSON.stringify(globalThis.jsLedger));'
    py_turn5_reset = 'print("PY_AFTER_RESET", "totals" in globals(), "record_sample" in globals())'
    js_turn5_alive = 'console.log("JS_STILL_ALIVE", globalThis.jsLedger.paidTotal);'

    proc, _, llm = sb.run_scripted(
        [
            ("tool", "eval", {"language": "py", "title": "py-init", "code": py_turn1}),
            ("tool", "eval", {"language": "py", "title": "py-mutate", "code": py_turn2}),
            ("tool", "eval", {"language": "py", "title": "py-error", "code": py_turn3_err}),
            ("tool", "eval", {"language": "py", "title": "py-recover", "code": py_turn4_recover}),
            ("tool", "eval", {"language": "js", "title": "js-init", "code": js_turn1}),
            ("tool", "eval", {"language": "js", "title": "js-mutate", "code": js_turn2}),
            ("tool", "eval", {"language": "js", "title": "js-error", "code": js_turn3_err}),
            ("tool", "eval", {"language": "js", "title": "js-recover", "code": js_turn4_recover}),
            ("tool", "eval", {"language": "py", "title": "py-reset", "reset": True, "code": py_turn5_reset}),
            ("tool", "eval", {"language": "js", "title": "js-alive-check", "code": js_turn5_alive}),
            "EVAL-SESSION-COMPLETE",
        ],
        "Python과 JS eval 커널 상태 유지 및 복구를 테스트해줘",
        ws,
        extra_args=["--tools", "eval,read"],
    )

    reqs = llm.main_requests()
    eval_schema = next(
        (t["function"]["parameters"] for t in (reqs[0].get("tools", []) if reqs else []) if t["function"]["name"] == "eval"),
        {},
    )
    check(
        "2) eval 도구 스키마에 language(py|js), code, title, timeout, reset 파라미터가 선언됨",
        proc.returncode == 0
        and eval_schema.get("properties", {}).get("language", {}).get("enum") == ["py", "js"]
        and {"language", "code", "title", "timeout", "reset"} <= set(eval_schema.get("properties", {})),
        f"rc={proc.returncode} schema={eval_schema}",
    )

    res = llm.tool_results()
    # metrics.csv latency_ms 합계 계산: 18+42+27+21+39+31+19+45+29+22+41+33+20+44+28+17+46+30+23+40+26+19+43+32+24 = 759
    check(
        "3) Python Turn 1: metrics.csv 파싱 및 최상위 변수·함수 정의 (25건, 합계 759)",
        len(res) >= 1 and "PY_INIT 25 759" in res[0],
        res[0] if res else "no result",
    )

    check(
        "4) Python Turn 2: 이전 턴의 totals 변수와 record_sample() 함수가 그대로 유지·변이됨 (26건, 합계 809)",
        len(res) >= 2 and "PY_MUTATED 26 809" in res[1],
        res[1] if len(res) > 1 else "missing",
    )

    check(
        "5) Python 오류 복구: Turn 3 ZeroDivisionError([exit code 1]) 이후에도 Turn 4 커널 상태 유지 (27건, 합계 834)",
        len(res) >= 4
        and "ZeroDivisionError" in res[2]
        and "[exit code 1]" in res[2]
        and "PY_RECOVERED 27 834" in res[3],
        f"err={res[2] if len(res) > 2 else ''!r} rec={res[3] if len(res) > 3 else ''!r}",
    )

    # orders.json paid: 120 + 250 + 130 = 500 (3건)
    check(
        "6) Bun JS Turn 1: Bun.file('orders.json').json()으로 구조화 집계 (paidCount=3, paidTotal=500)",
        len(res) >= 5 and '"paidCount":3,"paidTotal":500' in res[4],
        res[4] if len(res) > 4 else "missing",
    )

    check(
        "7) Bun JS Turn 2: 이전 턴의 globalThis.jsLedger 상태가 유지·변이됨 (paidCount=4, paidTotal=600)",
        len(res) >= 6 and '"paidCount":4,"paidTotal":600' in res[5],
        res[5] if len(res) > 5 else "missing",
    )

    check(
        "8) Bun JS 오류 복구: Turn 3 Error([exit code 1]) 이후에도 Turn 4 커널 상태 유지 (paidTotal=600)",
        len(res) >= 8
        and "synthetic-js-failure" in res[6]
        and "[exit code 1]" in res[6]
        and '"paidCount":4,"paidTotal":600' in res[7],
        f"err={res[6] if len(res) > 6 else ''!r} rec={res[7] if len(res) > 7 else ''!r}",
    )

    check(
        "9) 선택적 커널 reset: language='py', reset=True는 Python 상태만 초기화하고 JS 커널 상태(600)는 보존",
        len(res) >= 10
        and "PY_AFTER_RESET False False" in res[8]
        and "JS_STILL_ALIVE 600" in res[9],
        f"py_reset={res[8] if len(res) > 8 else ''!r} js_alive={res[9] if len(res) > 9 else ''!r}",
    )

    # 10~11. omp read CLI (파일, 라인 슬라이스, JSON jq 쿼리, 디렉터리)
    pr_file = sb.omp(["read", str(ws / "orders.json")], ws)
    pr_range = sb.omp(["read", f"{ws / 'metrics.csv'}:10-12"], ws)
    pr_jq = sb.omp(["read", f"{ws / 'orders.json'}?q=[.[] | select(.status==\"paid\") | .customer]"], ws)
    check(
        "10) omp read <file>, 라인 범위(:10-12), JSON jq 쿼리(?q=...) 모두 정상 반환",
        pr_file.returncode == 0
        and "ORD-101" in pr_file.stdout
        and pr_range.returncode == 0
        and "10,auth,22" in pr_range.stdout
        and "[Showing lines" in pr_range.stdout
        and pr_jq.returncode == 0
        and json.loads(pr_jq.stdout) == ["alice", "carol", "erin"],
        f"range={pr_range.stdout[:180]!r} jq={pr_jq.stdout[:180]!r}",
    )

    pr_dir = sb.omp(["read", str(ws)], ws)
    check(
        "11) omp read <dir>가 디렉터리 목록(orders.json, metrics.csv)을 구조화해 출력함",
        pr_dir.returncode == 0
        and "orders.json" in pr_dir.stdout
        and "metrics.csv" in pr_dir.stdout,
        pr_dir.stdout[:300],
    )

finish()
