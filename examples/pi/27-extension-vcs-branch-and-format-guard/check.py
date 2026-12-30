"""PI-27 검증: Git 보호 브랜치 가드(pi.exec), Python/JSON 문법 검증(tool_result), 확장 간 pi.events JSONL 감사 로그."""
import sys

sys.dont_write_bytecode = True

import json
import pathlib
import shutil
import subprocess

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )


with PiSandbox("pi-27") as sb:
    # 1. 샌드박스 내부에 완전 격리된 임시 Git 저장소 구성 (원본 레포 오염 0)
    repo = sb.root / "demo-repo"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.name", "Seminar Bot")
    git(repo, "config", "user.email", "seminar@example.test")
    (repo / "README.md").write_text("# Demo Repo\nstatus: initial\n", encoding="utf-8")
    git(repo, "add", "README.md")
    git(repo, "commit", "-m", "initial commit")

    # 두 확장 파일(01-branch-and-format.ts, 02-audit-listener.ts)을 임시 저장소에 배치
    shutil.copytree(HERE / ".pi", repo / ".pi")

    audit_log = sb.root / "vcs-audit.jsonl"
    env = {"PI_AUDIT_LOG": str(audit_log)}

    # 2. main 브랜치: write/edit 차단, read는 정상 허용
    proc_main, _, llm_main = sb.run_scripted(
        [
            ("tool", "read", {"path": "README.md"}),
            ("tool", "write", {"path": "blocked.py", "content": "print('should not exist')\n"}),
            ("tool", "edit", {"path": "README.md", "edits": [{"oldText": "initial", "newText": "edited"}]}),
            "MAIN-BRANCH-DONE",
        ],
        "main 브랜치에서 파일 읽기 및 수정 시도",
        repo,
        approve=True,
        extra_env=env,
    )
    check("main 브랜치 실행 정상 종료", proc_main.returncode == 0, proc_main.stderr[-400:])

    main_results = llm_main.tool_results()
    check(
        "main 브랜치에서도 읽기 전용 read(README.md)는 정상 허용됨",
        any("status: initial" in r for r in main_results),
        str(main_results)[:500],
    )
    check(
        "main 브랜치에서 write(blocked.py)가 [vcs-guard]로 차단되고 파일이 생성되지 않음",
        any("[vcs-guard]" in r and 'Protected branch "main"' in r and "blocked.py" in r for r in main_results)
        and not (repo / "blocked.py").exists(),
        str(main_results)[:600],
    )
    check(
        "main 브랜치에서 edit(README.md)도 [vcs-guard]로 차단되고 원본이 보존됨",
        any("[vcs-guard]" in r and 'Protected branch "main"' in r and "README.md" in r for r in main_results)
        and "status: initial" in (repo / "README.md").read_text(encoding="utf-8"),
        str(main_results)[:600],
    )

    # 3. feature/demo 브랜치로 전환 후 bad/good .py 및 .json 작성 + edit 검증
    git(repo, "checkout", "-b", "feature/demo")

    proc_feat, _, llm_feat = sb.run_scripted(
        [
            ("tool", "write", {"path": "bad.py", "content": "def broken(:\n    return 1\n"}),
            ("tool", "write", {"path": "bad.json", "content": '{"ok": true,}\n'}),
            ("tool", "write", {"path": "good.py", "content": "def add(a: int, b: int) -> int:\n    return a + b\n"}),
            ("tool", "write", {"path": "good.json", "content": '{"service": "billing", "ok": true}\n'}),
            (
                "tool",
                "edit",
                {
                    "path": "good.py",
                    "edits": [{"oldText": "return a + b", "newText": "return a + b + 0"}],
                },
            ),
            "FEATURE-BRANCH-DONE",
        ],
        "feature/demo 브랜치에서 Python/JSON 파일 작성 및 편집",
        repo,
        approve=True,
        extra_env=env,
    )
    check("feature/demo 브랜치 실행 정상 종료", proc_feat.returncode == 0, proc_feat.stderr[-400:])

    feat_results = llm_feat.tool_results()
    check(
        "feature/demo 브랜치에서는 write/edit가 허용되어 4개 파일이 실제 생성됨",
        all((repo / name).exists() for name in ("bad.py", "bad.json", "good.py", "good.json")),
    )
    check(
        "문법 오류가 있는 bad.py 작성 시 tool_result에 [FORMAT-GUARD:ERROR] + SyntaxError 피드백이 추가됨",
        any("[FORMAT-GUARD:ERROR]" in r and "bad.py" in r and "SyntaxError" in r for r in feat_results),
        str(feat_results)[:800],
    )
    check(
        "잘못된 JSON(bad.json) 작성 시 tool_result에 [FORMAT-GUARD:ERROR] JSON 검증 오류가 추가됨",
        any("[FORMAT-GUARD:ERROR]" in r and "bad.json" in r and "JSON validation failed" in r for r in feat_results),
        str(feat_results)[:800],
    )
    check(
        "정상 Python(good.py write/edit) 및 정상 JSON(good.json)은 [FORMAT-GUARD:OK]로 통과함",
        sum("[FORMAT-GUARD:OK] Python syntax check passed for good.py" in r for r in feat_results) >= 2
        and any("[FORMAT-GUARD:OK] JSON validation passed for good.json" in r for r in feat_results),
        str(feat_results)[:800],
    )

    # 4. pi.events 기반 02-audit-listener.ts JSONL 감사 로그 검증
    check("02-audit-listener.ts가 PI_AUDIT_LOG JSONL 파일을 생성함", audit_log.exists())
    records = (
        [json.loads(line) for line in audit_log.read_text(encoding="utf-8").splitlines() if line.strip()]
        if audit_log.exists()
        else []
    )
    kinds = [r.get("kind") for r in records]
    check(
        "감사 로그에 두 확장 간 pi.events 통신(branch_blocked, branch_allowed, lint_error, lint_ok)이 모두 기록됨",
        all(r.get("listener") == "02-audit-listener" for r in records)
        and kinds.count("branch_blocked") == 2
        and kinds.count("branch_allowed") == 5
        and kinds.count("lint_error") == 2
        and kinds.count("lint_ok") == 3,
        f"kinds={kinds} count={len(records)}",
    )
    check(
        "lint_error 레코드에 python(bad.py)과 json(bad.json) 메타데이터가 정확히 포함됨",
        any(r.get("kind") == "lint_error" and r.get("language") == "python" and r.get("path") == "bad.py" for r in records)
        and any(r.get("kind") == "lint_error" and r.get("language") == "json" and r.get("path") == "bad.json" for r in records),
        str([r for r in records if r.get("kind") == "lint_error"])[:600],
    )

finish()
