"""PI-30 검증: Pi Package 전체 CLI 수명주기(install -l -> list -> 필터링 실행 -> remove -l) 확인."""
import json
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
KIT_DIR = (HERE / "team-kit").resolve()

with PiSandbox("pi-30") as sb:
    ws = sb.root / "project-workspace"
    ws.mkdir(parents=True)
    settings_path = ws / ".pi" / "settings.json"

    # 1. pi install <path> -l --approve -> .pi/settings.json 생성 및 기록
    p_install = sb.pi(
        ["--agent-dir", str(sb.agent_dir), "install", str(KIT_DIR), "-l", "--approve"],
        ws,
    )
    check(
        "(a) pi install <team-kit> -l --approve 성공 및 .pi/settings.json 생성",
        p_install.returncode == 0 and settings_path.exists(),
        f"rc={p_install.returncode} stdout={p_install.stdout[:300]} stderr={p_install.stderr[:300]}",
    )
    installed_cfg = json.loads(settings_path.read_text(encoding="utf-8")) if settings_path.exists() else {}
    installed_pkgs = installed_cfg.get("packages", [])
    check(
        "(a) .pi/settings.json packages 배열에 로컬 team-kit 경로가 기록됨",
        len(installed_pkgs) == 1 and "team-kit" in str(installed_pkgs[0]),
        str(installed_cfg),
    )

    # 2. pi list --approve vs --no-approve
    p_list_ok = sb.pi(["--agent-dir", str(sb.agent_dir), "list", "--approve"], ws)
    p_list_untrusted = sb.pi(["--agent-dir", str(sb.agent_dir), "list", "--no-approve"], ws)
    check(
        "(b) pi list --approve 출력에 설치된 team-kit 패키지가 표시됨",
        p_list_ok.returncode == 0 and "team-kit" in p_list_ok.stdout,
        f"rc={p_list_ok.returncode} stdout={p_list_ok.stdout[:400]} stderr={p_list_ok.stderr[:300]}",
    )
    check(
        "(b) Project Trust 경계: pi list --no-approve에서는 프로젝트 로컬 패키지가 숨겨짐",
        p_list_untrusted.returncode == 0 and "team-kit" not in p_list_untrusted.stdout,
        f"stdout={p_list_untrusted.stdout[:400]}",
    )

    # 3. 필터링 적용 전 vs 후 대조: 먼저 필터링 없는 기본 상태에서는 deprecated 도구도 로드됨
    proc_all, _, llm_all = sb.run_scripted(
        ["UNFILTERED-OK"],
        "도구 목록만 확인해줘",
        ws,
        approve=True,
    )
    tools_unfiltered = llm_all.tool_names(llm_all.main_requests()[0]) if llm_all.main_requests() else []
    check(
        "(c-전) 필터 미적용 상태에서는 활성·레거시 확장 도구 3종이 모두 로드됨",
        proc_all.returncode == 0
        and {"kit_release_check", "kit_deploy_info", "kit_deprecated_ping"}.issubset(set(tools_unfiltered)),
        f"tools_unfiltered={tools_unfiltered} stderr={proc_all.stderr[:300]}",
    )

    # 4. .pi/settings.json을 객체 형태(object form)로 전환하여 !pattern 리소스 필터링 적용
    source_entry = installed_pkgs[0] if isinstance(installed_pkgs[0], str) else installed_pkgs[0].get("source", str(KIT_DIR))
    filtered_cfg = {
        "$schema": "https://pi.dev/schemas/settings.schema.json",
        "theme": "team-ocean",
        "packages": [
            {
                "source": source_entry,
                "extensions": ["extensions/*.ts", "!extensions/deprecated.ts"],
                "skills": ["skills/**", "!skills/legacy-ops/**"],
                "prompts": ["prompts/*.md", "!prompts/legacy-brief.md"],
                "themes": ["themes/*.json"],
            }
        ],
    }
    settings_path.write_text(json.dumps(filtered_cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    # 5. 필터링된 상태로 실제 pi 실행: 활성 리소스 로드 + deprecated/legacy 제외 확인
    proc_filt, _, llm_filt = sb.run_scripted(
        [
            ("tool", "kit_release_check", {"version": "v1.2.0"}),
            ("tool", "kit_deploy_info", {}),
            "FILTERED-DONE",
        ],
        "/release-brief v1.2.0",
        ws,
        approve=True,
        extra_args=["--use-theme", "team-ocean"],
    )
    reqs_filt = llm_filt.main_requests()
    tools_filt = llm_filt.tool_names(reqs_filt[0]) if reqs_filt else []
    req0_text = json.dumps(reqs_filt[0], ensure_ascii=False) if reqs_filt else ""
    results_filt = llm_filt.tool_results()

    check(
        "(c) 필터링 실행 정상 종료 + 번들 테마(team-ocean) 경고 없이 로드됨",
        proc_filt.returncode == 0 and "invalid theme" not in proc_filt.stderr.lower() and "unknown theme" not in proc_filt.stderr.lower(),
        f"rc={proc_filt.returncode} stderr={proc_filt.stderr[:400]}",
    )
    check(
        "(c) extensions 필터: 활성 도구(kit_release_check, kit_deploy_info) 유지 및 deprecated(kit_deprecated_ping) 제외",
        "kit_release_check" in tools_filt
        and "kit_deploy_info" in tools_filt
        and "kit_deprecated_ping" not in tools_filt,
        f"tools_filt={tools_filt}",
    )
    check(
        "(c) skills & prompts 필터: kit-ops와 /release-brief 확장됨, legacy-ops·legacy-brief 제외됨",
        "kit-ops" in req0_text
        and "legacy-ops" not in req0_text
        and "[TEAM-RELEASE-BRIEF] 버전 v1.2.0" in req0_text,
        f"kit-ops={'kit-ops' in req0_text} legacy-ops={'legacy-ops' in req0_text} brief={'[TEAM-RELEASE-BRIEF]' in req0_text}",
    )
    check(
        "(c) 활성 확장 도구 실행 결과(KIT-RELEASE-READY:v1.2.0, KIT-DEPLOY-CHANNEL:stable-eu-west) 확인",
        any("KIT-RELEASE-READY:v1.2.0" in r for r in results_filt)
        and any("KIT-DEPLOY-CHANNEL:stable-eu-west" in r for r in results_filt),
        str(results_filt),
    )

    # 5b. RPC get_commands로 legacy-brief 프롬프트 제외 여부까지 이중 확인
    p_rpc = sb.pi(
        [
            "--agent-dir", str(sb.agent_dir),
            "--no-session", "--offline", "--approve",
            "--mode", "rpc", "--model", "fake/echo",
        ],
        ws,
        stdin_text=json.dumps({"id": "c1", "type": "get_commands"}) + "\n",
    )
    rpc_cmds = []
    for line in p_rpc.stdout.splitlines():
        if line.strip().startswith("{"):
            obj = json.loads(line)
            if obj.get("id") == "c1" and obj.get("type") == "response":
                rpc_cmds = [c.get("name") for c in obj.get("data", {}).get("commands", [])]
    check(
        "(c) get_commands 확인: release-brief·skill:kit-ops 노출, legacy-brief·skill:legacy-ops 미노출",
        "release-brief" in rpc_cmds
        and "legacy-brief" not in rpc_cmds
        and "skill:kit-ops" in rpc_cmds
        and "skill:legacy-ops" not in rpc_cmds,
        f"rpc_cmds={rpc_cmds}",
    )

    # 6. pi remove <source> -l --approve -> .pi/settings.json 및 pi list에서 깨끗하게 제거
    p_remove = sb.pi(
        ["--agent-dir", str(sb.agent_dir), "remove", str(KIT_DIR), "-l", "--approve"],
        ws,
    )
    after_cfg = json.loads(settings_path.read_text(encoding="utf-8")) if settings_path.exists() else {}
    p_list_after = sb.pi(["--agent-dir", str(sb.agent_dir), "list", "--approve"], ws)
    check(
        "(d) pi remove <source> -l --approve 성공 및 .pi/settings.json·pi list에서 완전히 제거됨",
        p_remove.returncode == 0
        and len(after_cfg.get("packages", [])) == 0
        and "team-kit" not in p_list_after.stdout,
        f"rc={p_remove.returncode} after_cfg={after_cfg} list_after={p_list_after.stdout[:300]} stderr={p_remove.stderr[:300]}",
    )
    proc_after, _, llm_after = sb.run_scripted(["AFTER-REMOVE-OK"], "도구 확인", ws, approve=True)
    tools_after = llm_after.tool_names(llm_after.main_requests()[0]) if llm_after.main_requests() else []
    check(
        "(d) 제거 후 실행된 세션에 kit_release_check/kit_deploy_info 도구가 로드되지 않음",
        proc_after.returncode == 0 and "kit_release_check" not in tools_after and "kit_deploy_info" not in tools_after,
        f"tools_after={tools_after}",
    )

finish()
