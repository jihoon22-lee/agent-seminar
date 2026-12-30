"""V2-03 검증: --standalone + --worktree + --archived + --format json 격리 동작 확인."""
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

with OpenCodeV2Sandbox("v2-03") as sb:
    repo = sb.root / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main", "-q"], cwd=str(repo), check=True)
    (repo / "app.txt").write_text("original\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(repo), check=True)
    subprocess.run(["git", "-c", "user.name=demo", "-c", "user.email=demo@example.com", "commit", "-m", "init", "-q"], cwd=str(repo), check=True)

    # worktree 안에서 파일을 써도 메인 repo는 건드리지 않는지 확인
    proc, events, llm = sb.run_scripted(
        [
            ("tool", "shell", {"command": "echo modified > app.txt && pwd", "description": "edit inside worktree"}),
            "WORKTREE-OK",
        ],
        "edit in worktree",
        repo,
        extra_args=["--worktree", "feature-exp"],
    )
    check("--worktree 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    check("stderr에 생성된 worktree 경로 출력", "worktree " in proc.stderr, proc.stderr[:400])
    check("JSONL 이벤트 스트림 파싱 성공(text 이벤트 포함)",
          any(e.get("type") == "text" and "WORKTREE-OK" in str(e) for e in events),
          str(events[-2:]))

    wt_out = subprocess.run(["git", "worktree", "list"], cwd=str(repo), capture_output=True, text=True, check=True).stdout
    check("git worktree list에 새 worktree 등록됨", len(wt_out.strip().splitlines()) >= 2, wt_out)
    check("메인 작업 트리의 app.txt는 원본 그대로 보존됨", (repo / "app.txt").read_text(encoding="utf-8").strip() == "original")

finish()
