"""V2-34 종합 검증: --worktree 격리 + pr-reviewer 에이전트 + VCS/품질게이트 플러그인 + 리뷰 스킬 + opencode stats --json."""
import json
import pathlib
import shutil
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def init_sandbox_repo(dest: pathlib.Path) -> pathlib.Path:
    """현재 예제 파일들을 임시 git 저장소(main 브랜치)로 복제·초기 커밋한다."""
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copytree(HERE / ".opencode", dest / ".opencode")
    shutil.copytree(HERE / "src", dest / "src")
    shutil.copy2(HERE / ".gitignore", dest / ".gitignore")
    subprocess.run(["git", "init", "-b", "main", "-q"], cwd=str(dest), check=True)
    subprocess.run(["git", "add", "."], cwd=str(dest), check=True)
    subprocess.run(
        ["git", "-c", "user.name=ci-bot", "-c", "user.email=ci@example.com", "commit", "-m", "init billing repo", "-q"],
        cwd=str(dest),
        check=True,
    )
    return dest


with OpenCodeV2Sandbox("v2-34-pr-gate") as sb:
    repo = init_sandbox_repo(sb.root / "repo")
    orig_billing = (repo / "src" / "billing.ts").read_text(encoding="utf-8")

    # 1. 커스텀 읽기 전용 pr-reviewer 에이전트 등록 및 권한 검증
    agents = sb.debug_agents(repo)
    reviewer = next((a for a in agents if a.get("id") == "pr-reviewer"), None)
    perms = (reviewer or {}).get("permissions", [])
    check(
        "debug agents에 pr-reviewer 등록 및 write/edit/shell 전부 deny 정책 적용 확인",
        reviewer is not None
        and any(p.get("action") == "write" and p.get("effect") == "deny" for p in perms)
        and any(p.get("action") == "edit" and p.get("effect") == "deny" for p in perms)
        and any(p.get("action") == "shell" and p.get("effect") == "deny" for p in perms),
        str(perms),
    )

    # 2. 보호 브랜치(main) 직접 수정 시도 -> pr-gate 플러그인이 차단하고 main 워킹 트리 보존
    proc_main, _, llm_main = sb.run_scripted(
        [
            ("tool", "write", {"path": "src/billing.ts", "content": "// illegal direct edit on main\n"}),
            "MAIN-BLOCKED-OK",
        ],
        "main 브랜치에서 직접 billing.ts 수정",
        repo,
    )
    check(
        "보호 브랜치 게이트: main 브랜치 직접 write 차단([pr-gate:protected-branch]) + 원본 파일 불변",
        proc_main.returncode == 0
        and any("[pr-gate:protected-branch]" in r for r in llm_main.tool_results())
        and (repo / "src" / "billing.ts").read_text(encoding="utf-8") == orig_billing,
        str(llm_main.tool_results())[:500],
    )

    # 3. --worktree 격리 수정: 금지 마커 차단 후 클린 패치 허용 + pr_diff_gate PASS 검증
    bad_code = orig_billing + "\n// TODO(NO-MERGE) temporary bypass\n"
    clean_code = orig_billing + "\nexport function calculateTax(subtotal: number, rate = 0.1): number {\n  return Math.max(0, Math.round(subtotal * rate));\n}\n"
    proc_wt, _, llm_wt = sb.run_scripted(
        [
            ("tool", "write", {"path": "src/billing.ts", "content": bad_code}),
            ("tool", "write", {"path": "src/billing.ts", "content": clean_code}),
            ("tool", "pr_diff_gate", {}),
            "WORKTREE-PATCH-DONE",
        ],
        "worktree에서 세금 계산 함수를 안전하게 추가하고 diff 게이트 점검",
        repo,
        extra_args=["--worktree", "pr-fix-tax"],
    )
    wt_results = llm_wt.tool_results()
    check("격리 --worktree 수정 세션 정상 종료 + stderr에 worktree 경로 출력", proc_wt.returncode == 0 and "worktree " in proc_wt.stderr, proc_wt.stderr[-400:])
    check(
        "품질 마커 게이트: worktree 내에서도 TODO(NO-MERGE) 포함 쓰기는 [pr-gate:quality-marker]로 차단됨",
        any("[pr-gate:quality-marker]" in r for r in wt_results),
        str(wt_results[:2])[:500],
    )
    gate_json = {}
    for r in wt_results:
        if '"gateVerdict"' in r:
            gate_json = json.loads(r[r.find("{") : r.rfind("}") + 1])
    check(
        "VCS Diff 게이트(pr_diff_gate): worktree 격리(isWorktree=true) + src/billing.ts 변경 감지 + gateVerdict=PASS",
        gate_json.get("isWorktree") is True
        and gate_json.get("isProtectedBranch") is False
        and "src/billing.ts" in (gate_json.get("changedFiles") or [])
        and gate_json.get("gateVerdict") == "PASS"
        and gate_json.get("violations") == [],
        str(gate_json),
    )

    wt_list_out = subprocess.run(["git", "worktree", "list"], cwd=str(repo), capture_output=True, text=True, check=True).stdout
    check(
        "Git 격리 보장: git worktree list에 새 worktree 등록됨 & 메인 repo src/billing.ts 원본 그대로 보존",
        len(wt_list_out.strip().splitlines()) >= 2 and (repo / "src" / "billing.ts").read_text(encoding="utf-8") == orig_billing,
        wt_list_out,
    )

    # 4. --agent pr-reviewer + --worktree + pr-review-checklist 스킬로 읽기 전용 리뷰 실행
    proc_rev, events_rev, llm_rev = sb.run_scripted(
        [
            ("tool", "skill", {"id": "pr-review-checklist"}),
            ("tool", "read", {"path": "src/billing.ts"}),
            ("tool", "pr_diff_gate", {}),
            ("tool", "write", {"path": "src/billing.ts", "content": "// reviewer must not write\n"}),
            ("tool", "shell", {"command": "echo reviewer-shell-blocked", "description": "blocked"}),
            "[PR-VERDICT: APPROVE] clean worktree verified",
        ],
        "PR 체크리스트에 따라 코드 리뷰 수행",
        repo,
        extra_args=["--agent", "pr-reviewer", "--worktree", "pr-review-check"],
    )
    rev_results = llm_rev.tool_results()
    rev_tool_evs = [e for e in events_rev if e.get("type") == "tool_use"]
    rev_gate = {}
    for r in rev_results:
        if '"gateVerdict"' in r:
            rev_gate = json.loads(r[r.find("{") : r.rfind("}") + 1])

    check(
        "pr-reviewer 에이전트: 리뷰 체크리스트 스킬 로드 + billing.ts 읽기 + cleanDiff=true/PASS 판정 성공",
        proc_rev.returncode == 0
        and any("[PR-VERDICT: APPROVE]" in r for r in rev_results)
        and any("calculateSubtotal" in r for r in rev_results)
        and rev_gate.get("cleanDiff") is True
        and rev_gate.get("gateVerdict") == "PASS",
        f"rev_gate={rev_gate} results={str(rev_results[:3])[:400]}",
    )
    write_denied = any(e.get("part", {}).get("tool") == "write" and e.get("part", {}).get("state", {}).get("status") == "error" for e in rev_tool_evs)
    shell_denied = any(e.get("part", {}).get("tool") == "shell" and e.get("part", {}).get("state", {}).get("status") == "error" for e in rev_tool_evs)
    check(
        "pr-reviewer 읽기 전용 강제: --auto여도 write와 shell 시도가 모두 error로 차단됨",
        write_denied and shell_denied,
        f"write_denied={write_denied} shell_denied={shell_denied}",
    )

    # 5. opencode stats --json 사용량 텔레메트리 검증
    stats_proc = sb.opencode(["stats", "--json", "--project", ".", "--all", "--full"], repo)
    check("opencode stats --json --project . --all --full 정상 종료", stats_proc.returncode == 0, stats_proc.stderr[-300:])
    stats_text = stats_proc.stdout
    stats = json.loads(stats_text[stats_text.find("{") :])
    usage_by_name = {u.get("name"): u for u in (stats.get("tools", {}).get("usage") or [])}
    totals = stats.get("tools", {}).get("totals") or {}
    models = stats.get("models") or []
    check(
        "stats --json 텔레메트리 정확성: 세션>=3, 토큰>0, 도구 호출/실패 집계(skill·read·write·pr_diff_gate) 및 fake/echo 모델 기록",
        stats.get("sessions", 0) >= 3
        and stats.get("prompts", 0) >= 3
        and stats.get("tokens", {}).get("input", 0) > 0
        and stats.get("tokens", {}).get("output", 0) > 0
        and totals.get("calls", 0) >= 6
        and totals.get("failed", 0) >= 3
        and {"skill", "read", "write", "pr_diff_gate"} <= set(usage_by_name.keys())
        and any(m.get("model", {}).get("providerID") == "fake" and m.get("model", {}).get("id") == "echo" for m in models),
        json.dumps({"sessions": stats.get("sessions"), "totals": totals, "tools": sorted(usage_by_name.keys()), "models": models}, ensure_ascii=False),
    )

finish()
