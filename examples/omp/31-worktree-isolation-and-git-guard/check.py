"""OMP-31 검증: omp worktree CLI 라이프사이클 + bash.gitGuard 메인 체크아웃 차단 vs 워크트리 자동 백업 허용."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def git(repo: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


with OmpSandbox("omp-31") as sb:
    wt_base = sb.root / "managed-wt"
    wt_base.mkdir()
    wt_env = {"OMP_WORKTREE_DIR": str(wt_base)}

    # 1. 프로젝트 config.yml + --config 오버레이로 worktree.base 및 task.isolation 검증
    overlay_cfg = sb.root / "wt-overlay.yml"
    overlay_cfg.write_text(f"worktree:\n  base: {wt_base}\n", encoding="utf-8")
    cfg = sb.config_list(HERE, ["--config", str(overlay_cfg)])
    check(
        "1) config.yml(bash.gitGuard, task.isolation) + --config(worktree.base) 설정 정상 로드",
        cfg.get("bash.gitGuard", {}).get("value") is True
        and cfg.get("task.isolation.enabled", {}).get("value") is True
        and cfg.get("task.isolation.merge", {}).get("value") == "patch"
        and cfg.get("worktree.base", {}).get("value") == str(wt_base),
        str(
            {
                k: cfg.get(k, {}).get("value")
                for k in ("bash.gitGuard", "task.isolation.enabled", "task.isolation.merge", "worktree.base")
            }
        ),
    )

    # 2. 샌드박스(sb.root) 내부에 완전히 격리된 임시 Git 저장소 초기화
    repo = sb.root / "demo-repo"
    repo.mkdir()
    assert git(repo, "init", "-b", "main").returncode == 0
    assert git(repo, "config", "user.email", "demo@example.com").returncode == 0
    assert git(repo, "config", "user.name", "Demo Engineer").returncode == 0
    (repo / "app.txt").write_text("v1-baseline\n", encoding="utf-8")
    # 프로젝트 .omp/config.yml을 저장소에 커밋해 메인 체크아웃과 모든 연동 워크트리에 bash.gitGuard 적용
    (repo / ".omp").mkdir()
    (repo / ".omp" / "config.yml").write_text((HERE / ".omp" / "config.yml").read_text(encoding="utf-8"), encoding="utf-8")
    assert git(repo, "add", ".").returncode == 0
    assert git(repo, "commit", "-m", "initial commit").returncode == 0

    # 3. omp worktree add -b feat/wt-demo <wt1> -C <repo>
    wt1 = wt_base / "wt-feat"
    p_add1 = sb.omp(["worktree", "add", "-b", "feat/wt-demo", str(wt1), "-C", str(repo)], repo, extra_env=wt_env)
    wt1_branch = git(wt1, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    check(
        "2) omp worktree add -b feat/wt-demo 로 브랜치 연동 워크트리 생성 성공",
        p_add1.returncode == 0 and wt1.is_dir() and wt1_branch == "feat/wt-demo",
        f"rc={p_add1.returncode} branch={wt1_branch} out={p_add1.stdout} err={p_add1.stderr}",
    )

    # 4. omp worktree add --detach <wt2> HEAD -C <repo>
    wt2 = wt_base / "wt-review"
    p_add2 = sb.omp(["worktree", "add", "--detach", str(wt2), "HEAD", "-C", str(repo)], repo, extra_env=wt_env)
    wt2_branch = git(wt2, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    check(
        "3) omp worktree add --detach 로 detached HEAD 리뷰 워크트리 생성 성공",
        p_add2.returncode == 0 and wt2.is_dir() and wt2_branch == "HEAD",
        f"rc={p_add2.returncode} branch={wt2_branch} out={p_add2.stdout} err={p_add2.stderr}",
    )

    # 5. omp worktree list --json
    p_list = sb.omp(["worktree", "list", "--json"], repo, extra_env=wt_env)
    list_data = json.loads(p_list.stdout) if p_list.returncode == 0 else []
    by_path = {pathlib.Path(item["path"]).resolve(): item for item in list_data}
    check(
        "4) omp worktree list --json 에 두 관리 워크트리(feat/wt-demo, detached)가 정확히 보고됨",
        p_list.returncode == 0
        and len(list_data) == 2
        and wt1.resolve() in by_path
        and by_path[wt1.resolve()].get("branch") == "feat/wt-demo"
        and wt2.resolve() in by_path
        and "branch" not in by_path[wt2.resolve()]
        and all(pathlib.Path(item.get("parentRepo", "")).resolve() == repo.resolve() for item in list_data),
        f"rc={p_list.returncode} data={list_data}",
    )

    # 6. omp worktree clear --dry-run --json (활성 워크트리 보호) & --all --dry-run --json (정리 대상 미리보기)
    p_clear_dry = sb.omp(["worktree", "clear", "--dry-run", "--json"], repo, extra_env=wt_env)
    clear_dry = json.loads(p_clear_dry.stdout) if p_clear_dry.returncode == 0 else {}
    check(
        "5) omp worktree clear --dry-run --json 이 활성 워크트리 2개를 보존함(removed=0, kept=2)",
        p_clear_dry.returncode == 0 and clear_dry.get("removed") == 0 and clear_dry.get("kept") == 2,
        f"rc={p_clear_dry.returncode} out={p_clear_dry.stdout} err={p_clear_dry.stderr}",
    )

    p_clear_all = sb.omp(["worktree", "clear", "--all", "--dry-run", "--json"], repo, extra_env=wt_env)
    clear_all = json.loads(p_clear_all.stdout) if p_clear_all.returncode == 0 else {}
    would_remove = {pathlib.Path(p).resolve() for p in clear_all.get("wouldRemove", [])}
    check(
        "6) omp worktree clear --all --dry-run --json 이 삭제 예정 2개 경로를 보고하되 실제 디렉터리는 유지함",
        p_clear_all.returncode == 0
        and {wt1.resolve(), wt2.resolve()} <= would_remove
        and wt1.is_dir()
        and wt2.is_dir(),
        f"rc={p_clear_all.returncode} out={p_clear_all.stdout}",
    )

    # 7. 메인 체크아웃과 연동 워크트리 양쪽에 미커밋 변경 생성
    (repo / "app.txt").write_text("main-uncommitted-work\n", encoding="utf-8")
    (wt1 / "app.txt").write_text("wt1-uncommitted-experiment\n", encoding="utf-8")

    # 8. 메인 체크아웃에서 bash.gitGuard: true 검증 — git reset --hard 및 git stash 차단, git status 허용
    proc_main, _, llm_main = sb.run_scripted(
        [
            ("tool", "bash", {"command": "git reset --hard"}),
            ("tool", "bash", {"command": "git stash"}),
            ("tool", "bash", {"command": "git status --short"}),
            "MAIN-GUARD-DONE",
        ],
        "메인 체크아웃에서 git 명령 실행",
        repo,
        extra_env=wt_env,
    )
    main_res = llm_main.tool_results()
    check(
        "7) 메인 체크아웃에서 bash.gitGuard가 `git reset --hard`를 차단하고 작업 트리 변경을 보존함",
        proc_main.returncode == 0
        and len(main_res) >= 3
        and "git reset is blocked" in main_res[0]
        and (repo / "app.txt").read_text(encoding="utf-8") == "main-uncommitted-work\n",
        f"rc={proc_main.returncode} res0={main_res[0] if main_res else ''}",
    )
    check(
        "8) 메인 체크아웃에서 `git stash`도 차단되고 읽기 전용 `git status --short`는 정상 허용됨",
        len(main_res) >= 3
        and "git stash is blocked" in main_res[1]
        and "M app.txt" in main_res[2],
        f"res1={main_res[1] if len(main_res) > 1 else ''}\nres2={main_res[2] if len(main_res) > 2 else ''}",
    )

    # 9. 연동 워크트리(wt1)에서는 bash.gitGuard가 파괴 명령을 허용하되 refs/omp/discarded에 자동 백업 후 실행
    proc_wt, _, llm_wt = sb.run_scripted(
        [
            ("tool", "bash", {"command": "git reset --hard"}),
            ("tool", "bash", {"command": "git status --short"}),
            "WT-RESET-DONE",
        ],
        "워크트리에서 git reset --hard 실행",
        wt1,
        extra_env=wt_env,
    )
    wt_res = llm_wt.tool_results()
    check(
        "9) 연동 워크트리에서는 `git reset --hard`가 허용되며 OMP가 refs/omp/discarded에 변경을 자동 백업함",
        proc_wt.returncode == 0
        and len(wt_res) >= 2
        and "refs/omp/discarded" in wt_res[0]
        and "HEAD is now at" in wt_res[0],
        f"rc={proc_wt.returncode} res0={wt_res[0] if wt_res else ''}",
    )

    # 10. 실제 Git ref(refs/omp/discarded) 존재 + 워크트리 클린 복원 + 메인 체크아웃 격리 확인
    ref_check = git(repo, "rev-parse", "--verify", "refs/omp/discarded")
    wt1_status = git(wt1, "status", "--short").stdout.strip()
    check(
        "10) refs/omp/discarded 복구 ref가 실제 생성되었고, wt1은 클린 복원되었으며 메인 작업 트리는 전혀 영향 없음",
        ref_check.returncode == 0
        and wt1_status == ""
        and (wt1 / "app.txt").read_text(encoding="utf-8") == "v1-baseline\n"
        and (repo / "app.txt").read_text(encoding="utf-8") == "main-uncommitted-work\n",
        f"ref_rc={ref_check.returncode} wt1_status={wt1_status!r}",
    )

finish()
