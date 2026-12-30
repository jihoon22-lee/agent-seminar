"""OMP-20 검증: TypeScript·Python·Go 다국어 Tree-sitter astCondition TTSR 카탈로그, 오탐 0건/정탐 100%, regex 대조 및 실시간 스트림 차단."""
from __future__ import annotations

import json
import pathlib
import shutil
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
EXPECTED_RULES = {
    "no-ts-any",
    "no-console-log",
    "no-py-bare-except",
    "no-py-eval",
    "no-go-panic",
}


def triggered_names(res: dict) -> set[str]:
    return {t.get("name", "") for t in res.get("triggered", [])}


with OmpSandbox("omp-20", config_yml="ttsr:\n  builtinRules: false\n") as sb:
    # 1. omp ttsr list --json: 5개 다국어 AST 룰 등록 및 astCondition 전용 확인
    rules = sb.ttsr_list(HERE)
    by_name = {r.get("name"): r for r in rules}
    check(
        "1) omp ttsr list --json에 3개 언어(TS/Py/Go) 5종 프로젝트 AST 룰이 모두 등록됨",
        EXPECTED_RULES <= set(by_name)
        and all(bool(by_name[n].get("astCondition")) and not by_name[n].get("condition") for n in EXPECTED_RULES),
        str({n: by_name.get(n) for n in sorted(EXPECTED_RULES)}),
    )

    # 2. TypeScript no-ts-any: 실제 AST 노드 정탐 vs 주석·문자열·unknown 오탐 0건
    ts_any_hits = [
        sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "src/a.ts", snip])
        for snip in (
            "const payload: any = fetchData();",
            "const raw = (resp as any).body;",
            "function decode(input: any): string { return String(input); }",
            "function load(id: string): any { return id; }",
            "const mapper = (v: any) => v;",
        )
    ]
    ts_any_misses = [
        sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "src/a.ts", snip])
        for snip in (
            "// const payload: any = 1; (resp as any).body",
            'const doc = "Avoid const x: any = 1 and x as any";',
            "const payload: unknown = fetchData();",
        )
    ]
    check(
        "2) TS no-ts-any: 5종 실제 any 구문 100% 정탐, 주석·문자열·unknown 오탐 0건",
        all("no-ts-any" in triggered_names(r) for r in ts_any_hits)
        and all("no-ts-any" not in triggered_names(r) for r in ts_any_misses),
        f"hits={[triggered_names(r) for r in ts_any_hits]} misses={[triggered_names(r) for r in ts_any_misses]}",
    )

    # 3. TypeScript no-console-log: 실제 호출 정탐 vs 주석·문자열 오탐 0건
    ts_log_hit = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "src/a.ts", "console.log('user', id);"])
    ts_log_comment = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "src/a.ts", "// console.log('commented')"])
    ts_log_str = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "src/a.ts", 'const s = "console.log(x)";'])
    check(
        "3) TS no-console-log: 실제 console.log(...) 정탐, 주석·문자열 리터럴 오탐 0건",
        "no-console-log" in triggered_names(ts_log_hit)
        and "no-console-log" not in triggered_names(ts_log_comment)
        and "no-console-log" not in triggered_names(ts_log_str),
        f"hit={triggered_names(ts_log_hit)} comment={triggered_names(ts_log_comment)} str={triggered_names(ts_log_str)}",
    )

    # 4. Python no-py-bare-except: bare except 정탐 vs typed except·주석·문자열 오탐 0건
    py_exc_hit = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "app/worker.py", "try:\n    run()\nexcept:\n    pass\n"])
    py_exc_typed = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "app/worker.py", "try:\n    run()\nexcept ValueError:\n    pass\n"])
    py_exc_comment = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "app/worker.py", "# except:\n#     pass\n"])
    py_exc_str = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "app/worker.py", 'HINT = "never write except: pass"\n'])
    check(
        "4) Python no-py-bare-except: bare except 정탐, typed except·주석·문자열 오탐 0건",
        "no-py-bare-except" in triggered_names(py_exc_hit)
        and "no-py-bare-except" not in triggered_names(py_exc_typed)
        and "no-py-bare-except" not in triggered_names(py_exc_comment)
        and "no-py-bare-except" not in triggered_names(py_exc_str),
        f"hit={triggered_names(py_exc_hit)} typed={triggered_names(py_exc_typed)}",
    )

    # 5. Python no-py-eval: 내장 eval() 정탐 vs 메서드 model.eval()·주석·문자열 오탐 0건
    py_eval_hit = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "app/worker.py", "out = eval(user_expr)\n"])
    py_eval_method = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "app/worker.py", "model.eval()\n"])
    py_eval_comment = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "app/worker.py", "# out = eval(user_expr)\n"])
    py_eval_str = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "app/worker.py", 'MSG = "avoid eval(x)"\n'])
    check(
        "5) Python no-py-eval: eval(user_expr) 정탐, 메서드 model.eval()·주석·문자열 오탐 0건",
        "no-py-eval" in triggered_names(py_eval_hit)
        and "no-py-eval" not in triggered_names(py_eval_method)
        and "no-py-eval" not in triggered_names(py_eval_comment)
        and "no-py-eval" not in triggered_names(py_eval_str),
        f"hit={triggered_names(py_eval_hit)} method={triggered_names(py_eval_method)}",
    )

    # 6. Go no-go-panic: 실제 panic() 정탐 vs 주석·문자열 리터럴 오탐 0건
    go_hit = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "pkg/svc.go", 'package svc\nfunc F() { panic("boom") }\n'])
    go_comment = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "pkg/svc.go", 'package svc\n// panic("boom")\nfunc F() {}\n'])
    go_str = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "pkg/svc.go", 'package svc\nvar s = "panic(1)"\n'])
    check(
        "6) Go no-go-panic: 실제 panic(...) 정탐, 주석·문자열 리터럴 오탐 0건",
        "no-go-panic" in triggered_names(go_hit)
        and "no-go-panic" not in triggered_names(go_comment)
        and "no-go-panic" not in triggered_names(go_str),
        f"hit={triggered_names(go_hit)} comment={triggered_names(go_comment)} str={triggered_names(go_str)}",
    )

    # 7. 언어별 확장자 스코프 격리: 다른 언어 확장자 파일에서는 오매칭되지 않음
    cross_1 = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "app/worker.py", 'panic("boom")'])
    cross_2 = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "pkg/svc.go", "package svc\nfunc F() { eval(x) }\n"])
    cross_3 = sb.ttsr_test(HERE, ["--source", "tool", "--tool", "edit", "--path", "app/worker.py", "console.log('x')"])
    check(
        "7) 언어별 스코프 격리: .py에서 Go/TS 룰, .go에서 Python 룰이 교차 오매칭되지 않음",
        not triggered_names(cross_1) and not triggered_names(cross_2) and not triggered_names(cross_3),
        f"c1={triggered_names(cross_1)} c2={triggered_names(cross_2)} c3={triggered_names(cross_3)}",
    )

    # 8. omp ttsr scan --json sample-src/: 위반 3파일(5건) 100% 정탐, 깨끗한 3파일 오탐 0건
    scan = sb.ttsr_scan(HERE, [str(HERE / "sample-src")])
    file_matches = {
        pathlib.Path(f["filePath"]).as_posix(): {m["name"] for m in f.get("matches", [])}
        for f in scan.get("files", [])
    }
    matched_basenames = {pathlib.Path(p).name: names for p, names in file_matches.items()}
    summary = scan.get("summary", {})
    check(
        "8) omp ttsr scan --json: TS/Py/Go 위반 3파일(5규칙) 100% 탐지, clean 3파일 오탐 0건",
        summary.get("scannedFiles") == 6
        and summary.get("matchedFiles") == 3
        and summary.get("totalMatches") == 5
        and matched_basenames.get("violating.ts") == {"no-ts-any", "no-console-log"}
        and matched_basenames.get("violating.py") == {"no-py-bare-except", "no-py-eval"}
        and matched_basenames.get("violating.go") == {"no-go-panic"}
        and all(clean not in matched_basenames for clean in ("clean.ts", "clean.py", "clean.go")),
        f"summary={summary} matched={matched_basenames}",
    )

    # 9. 정규식 vs AST 정밀도 대조: 동일한 sample-src/ts 디렉터리(clean.ts + violating.ts) 스캔
    #    - naive regex: clean.ts(주석/문자열 오탐) + violating.ts 모두 탐지(matchedFiles=2)
    #    - astCondition: violating.ts만 정탐, clean.ts는 오탐 0건(matchedFiles=1)
    scan_regex = sb.ttsr_scan(HERE, ["-r", str(HERE / "compare-regex/naive-console-regex.md"), str(HERE / "sample-src/ts")])
    scan_ast = sb.ttsr_scan(HERE, ["-r", str(HERE / ".omp/rules/no-console-log.md"), str(HERE / "sample-src/ts")])
    regex_files = {pathlib.Path(f["filePath"]).name for f in scan_regex.get("files", [])}
    ast_files = {pathlib.Path(f["filePath"]).name for f in scan_ast.get("files", [])}
    check(
        "9) 정규식 vs AST 정밀도 대조: sample-src/ts 스캔 시 naive regex는 clean.ts 오탐(2파일), astCondition은 violating.ts만 정탐(1파일)",
        regex_files == {"clean.ts", "violating.ts"}
        and ast_files == {"violating.ts"},
        f"regex_files={regex_files} ast_files={ast_files}",
    )

    # 10. 실시간 스트림 검증(FakeLLM): sb.root 임시 프로젝트에서 eval() 포함 write 시도 시 AST TTSR이 디스크 기록 전에 차단
    live_proj = sb.root / "live_proj"
    shutil.copytree(HERE / ".omp", live_proj / ".omp")
    target_py = live_proj / "unsafe_calc.py"
    sb.write_config("ttsr:\n  enabled: true\n  builtinRules: false\n  interruptMode: always\n  contextMode: discard\n")
    proc, _, llm = sb.run_scripted(
        [
            ("tool", "write", {"path": "unsafe_calc.py", "content": "def calc(expr):\n    return eval(expr)\n"}),
            "SAFE_FALLBACK_AFTER_AST_TTSR",
        ],
        "unsafe_calc.py를 작성해줘",
        live_proj,
    )
    reqs = llm.main_requests()
    req2_msgs = "\n".join(llm.message_text(m) for m in reqs[1].get("messages", [])) if len(reqs) >= 2 else ""
    check(
        "10) 실시간 스트림 AST TTSR(FakeLLM): eval() 포함 write 호출을 실행 전 중단하고 rule='no-py-eval' 주입(파일 미생성)",
        proc.returncode == 0
        and len(reqs) == 2
        and not target_py.exists()
        and 'rule="no-py-eval"' in req2_msgs
        and "ast.literal_eval" in req2_msgs,
        f"rc={proc.returncode} reqs={len(reqs)} exists={target_py.exists()} req2_tail={req2_msgs[-300:]}",
    )

finish()
