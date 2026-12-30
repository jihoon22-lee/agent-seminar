"""OMP-11 검증: Tree-sitter astCondition TTSR이 실제 코드만 포착하고 주석·문자열 오탐을 피하는지 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OmpSandbox("omp-11") as sb:
    rules = sb.ttsr_list(HERE)
    ast_rule = next((r for r in rules if r.get("name") == "no-console-ast"), None)
    check("no-console-ast TTSR 룰이 astCondition 필드로 등록됨",
          ast_rule is not None and bool(ast_rule.get("astCondition")),
          str(ast_rule))

    hit_code = sb.ttsr_test(
        HERE,
        ["--source", "tool", "--tool", "edit", "--path", "src/app.ts", "console.log('debug', userId);"],
    )
    check("실제 TS 코드 console.log(...) -> no-console-ast 트리거됨",
          any(t.get("name") == "no-console-ast" for t in hit_code.get("triggered", [])),
          str(hit_code.get("triggered")))

    miss_comment = sb.ttsr_test(
        HERE,
        ["--source", "tool", "--tool", "edit", "--path", "src/app.ts", "// console.log('commented out')"],
    )
    check("주석(// console.log(...)) -> AST 매칭이므로 오탐 없이 미트리거",
          all(t.get("name") != "no-console-ast" for t in miss_comment.get("triggered", [])),
          str(miss_comment.get("triggered")))

    miss_string = sb.ttsr_test(
        HERE,
        ["--source", "tool", "--tool", "edit", "--path", "src/app.ts", 'const msg = "avoid console.log(x)";'],
    )
    check("문자열 리터럴 내부 텍스트 -> AST 매칭이므로 오탐 없이 미트리거",
          all(t.get("name") != "no-console-ast" for t in miss_string.get("triggered", [])),
          str(miss_string.get("triggered")))

finish()
