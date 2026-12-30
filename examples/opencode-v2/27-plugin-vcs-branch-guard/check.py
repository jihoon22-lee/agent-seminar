"""V2-27 검증: ctx.vcs(get/branch.list/status/diff) 기반 보호 브랜치 가드 — main 차단 & feature/* 허용."""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def git(cwd: pathlib.Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return proc.stdout.strip()


def read_jsonl(path: pathlib.Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def make_demo_repo(base: pathlib.Path) -> pathlib.Path:
    repo = base / "repo"
    repo.mkdir()
    shutil.copytree(HERE / ".opencode", repo / ".opencode")
    (repo / ".gitignore").write_text("logs/\n", encoding="utf-8")
    (repo / "app.txt").write_text("version=1\n", encoding="utf-8")
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.name", "seminar-bot")
    git(repo, "config", "user.email", "bot@example.invalid")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "initial commit")
    return repo


tmp_root = pathlib.Path(tempfile.mkdtemp(prefix="v2-27-vcs-"))
try:
    repo = make_demo_repo(tmp_root)
    log_path = repo / "logs" / "vcs-guard.jsonl"

    with OpenCodeV2Sandbox("v2-27") as sb:
        # 1. 보호 브랜치(main): write / edit / git push 차단, read 허용
        proc_main, _, llm_main = sb.run_scripted(
            [
                ("tool", "read", {"path": str(repo / "app.txt")}),
                ("tool", "write", {"path": str(repo / "blocked.txt"), "content": "nope\n"}),
                ("tool", "edit", {"path": str(repo / "app.txt"), "oldString": "version=1", "newString": "version=2"}),
                ("tool", "shell", {"command": "git push origin main", "description": "push to main"}),
                "MAIN-CHECK-DONE",
            ],
            "main 브랜치에서 파일 수정과 푸시를 시도해줘",
            repo,
        )
        check("main 브랜치 시나리오 opencode run 정상 종료", proc_main.returncode == 0, proc_main.stderr[-400:])
        res_main = llm_main.tool_results()
        check(
            "main 브랜치에서도 read 도구는 정상 허용됨",
            any("version=1" in r for r in res_main),
            str(res_main)[:400],
        )
        check(
            "main 브랜치에서 write가 차단되고 blocked.txt 파일이 생성되지 않음",
            not (repo / "blocked.txt").exists()
            and any("[v2-vcs-guard]" in r and "git switch -c feature/" in r for r in res_main),
            str(res_main)[:600],
        )
        check(
            "main 브랜치에서 edit와 git push가 차단되고 app.txt 내용이 변경되지 않음",
            (repo / "app.txt").read_text(encoding="utf-8") == "version=1\n"
            and sum(1 for r in res_main if "[v2-vcs-guard]" in r) == 3,
            str(res_main)[:700],
        )

        # 2. feature/add-metrics 브랜치로 전환 후 write / edit 허용, 단 HEAD:main 푸시는 여전히 차단!
        git(repo, "checkout", "-b", "feature/add-metrics")
        proc_feat, _, llm_feat = sb.run_scripted(
            [
                ("tool", "write", {"path": str(repo / "metrics.txt"), "content": "latency_ms=12\n"}),
                ("tool", "edit", {"path": str(repo / "app.txt"), "oldString": "version=1", "newString": "version=2"}),
                ("tool", "shell", {"command": "git add metrics.txt app.txt && git commit -m 'feat: metrics'", "description": "commit on feature"}),
                ("tool", "shell", {"command": "git push origin HEAD:main", "description": "sneaky push to main"}),
                "FEATURE-CHECK-DONE",
            ],
            "feature 브랜치에서 파일을 수정하고 커밋해줘",
            repo,
        )
        check("feature 브랜치 시나리오 opencode run 정상 종료", proc_feat.returncode == 0, proc_feat.stderr[-400:])
        res_feat = llm_feat.tool_results()
        check(
            "feature/add-metrics 브랜치에서는 write와 edit가 모두 허용되어 디스크에 반영됨",
            (repo / "metrics.txt").exists()
            and "latency_ms=12" in (repo / "metrics.txt").read_text(encoding="utf-8")
            and "version=2" in (repo / "app.txt").read_text(encoding="utf-8"),
            str(res_feat)[:500],
        )
        check(
            "feature/add-metrics 브랜치에서 git commit이 성공해 커밋 히스토리가 main과 분리됨",
            "feat: metrics" in git(repo, "log", "-1", "--pretty=%s")
            and "initial commit" == git(repo, "log", "main", "-1", "--pretty=%s"),
            git(repo, "log", "--oneline", "--all"),
        )
        check(
            "feature 브랜치에서도 보호 브랜치(main)를 목적지로 지정한 git push origin HEAD:main은 차단됨",
            any("[v2-vcs-guard]" in r and "HEAD:main" not in r and "보호 브랜치('main')" in r for r in res_feat),
            str(res_feat)[:600],
        )

        # 3. ctx.vcs 네이티브 API 반환 구조(provider, branch.current, branchList, status/diff) 로그 검증
        recs = read_jsonl(log_path)
        main_blocks = [r for r in recs if r.get("currentBranch") == "main" and r.get("decision") == "BLOCKED"]
        feat_allows = [r for r in recs if r.get("currentBranch") == "feature/add-metrics" and r.get("decision") == "ALLOW"]
        check(
            "ctx.vcs 텔레메트리가 provider='git', branchList(main+feature), statusCount/diffWorkingCount를 정확히 기록",
            len(main_blocks) == 3
            and len(feat_allows) >= 3
            and all(r.get("provider") == "git" for r in main_blocks)
            and any({"main", "feature/add-metrics"} <= set(r.get("branchList", [])) for r in feat_allows)
            and any(r.get("statusCount", 0) >= 1 and r.get("diffWorkingCount", 0) >= 1 for r in feat_allows),
            str(recs)[-700:],
        )

        # 4. 엣지 케이스: git 저장소가 아닌 일반 폴더에서는 fail-open으로 write 허용
        nongit = tmp_root / "nongit"
        nongit.mkdir()
        shutil.copytree(HERE / ".opencode", nongit / ".opencode")
        proc_ng, _, llm_ng = sb.run_scripted(
            [("tool", "write", {"path": str(nongit / "plain.txt"), "content": "ok-nongit\n"}), "NONGIT-DONE"],
            "일반 폴더에 파일 쓰기",
            nongit,
        )
        ng_recs = read_jsonl(nongit / "logs" / "vcs-guard.jsonl")
        check(
            "git 저장소가 아닌 폴더에서는 fail-open으로 write를 허용하고 non-git-or-detached 기록",
            proc_ng.returncode == 0
            and (nongit / "plain.txt").exists()
            and any(r.get("decision") == "ALLOW" and r.get("reason") == "non-git-or-detached" for r in ng_recs),
            str(ng_recs),
        )
finally:
    shutil.rmtree(tmp_root, ignore_errors=True)

finish()
