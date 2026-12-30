"""OMP-02 검증: omp render-system (-p, --no-project, --tool bash) 및 omp toks 오프라인 토크나이저 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OmpSandbox("omp-02") as sb:
    full = sb.render_system(HERE, ["-p"])
    check("omp render-system -p에 AGENTS.md 내용([CTX-MARKER-AGENTS]) 포함", "[CTX-MARKER-AGENTS]" in full)
    check("OMP 내부 URL 규약(agent://, help://)이 시스템 프롬프트에 포함", "agent://" in full and "help://" in full)

    no_proj = sb.render_system(HERE, ["-p", "--no-project"])
    check("--no-project 지정 시 AGENTS.md([CTX-MARKER-AGENTS])가 제외됨", "[CTX-MARKER-AGENTS]" not in no_proj)

    bash_prompt = sb.render_system(HERE, ["--tool", "bash"])
    check("--tool bash로 bash 도구 프롬프트만 단독 조회 성공", "bash" in bash_prompt.lower() and len(bash_prompt) > 100)

    toks = sb.omp(["toks", str(HERE / "AGENTS.md")], HERE)
    check("omp toks가 오프라인에서 토큰 수 집계 출력", toks.returncode == 0 and any(ch.isdigit() for ch in toks.stdout), toks.stdout)

finish()
