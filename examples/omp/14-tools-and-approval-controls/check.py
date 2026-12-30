"""OMP-14 검증: IDE 내장 도구(ast_edit, eval) 프롬프트 조회 및 --no-tools --tools read,grep 표면 잠금 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OmpSandbox("omp-14") as sb:
    eval_doc = sb.render_system(HERE, ["--tool", "eval"])
    task_doc = sb.render_system(HERE, ["--tool", "task"])
    check("내장 eval 도구 프롬프트에 ast_edit/lsp/debug 등 IDE 도구 안내가 포함됨",
          len(eval_doc) > 100 and "ast_edit" in eval_doc and "lsp" in eval_doc,
          eval_doc[:300])
    check("내장 task(병렬 서브에이전트) 도구 프롬프트 조회 성공", len(task_doc) > 100 and "task" in task_doc.lower())

    # --no-tools --tools read,grep 로 읽기 전용 2개 도구로 표면 잠금
    proc, _, llm = sb.run_scripted(
        ["LOCKED-OK"],
        "코드만 읽어줘",
        HERE,
        extra_args=["--no-tools", "--tools", "read,grep"],
    )
    check("--no-tools --tools read,grep 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    reqs = llm.main_requests()
    tools = llm.tool_names(reqs[0]) if reqs else []
    check("모델에 노출된 도구가 정확히 ['grep', 'read'] 2개로 잠김",
          tools == ["grep", "read"],
          str(tools))

finish()
