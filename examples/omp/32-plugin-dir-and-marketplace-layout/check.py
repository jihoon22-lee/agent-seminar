"""OMP-32 검증: --plugin-dir 로컬 멀티 리소스 플러그인 번들 + omp plugin list/doctor + --no-extensions/-e/--trusted-extension."""
from __future__ import annotations

import json
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
PLUGIN_DIR = HERE / "local-plugins" / "acme-kit"
PROJECT_DIR = HERE / "project"
TRUSTED_EXT = (HERE / "extra-ext" / "trusted-audit.ts").resolve()


with OmpSandbox("omp-32") as sb:
    # 실제 사용자 ~/.omp/plugins에 영향을 주지 않도록 HOME을 샌드박스 내부로 격리
    fake_home = sb.root / "home"
    fake_home.mkdir()
    iso_env = {"HOME": str(fake_home)}

    # 1. omp plugin list --json 검증
    p_list = sb.omp(["plugin", "list", "--json"], PROJECT_DIR, extra_env=iso_env)
    list_data = json.loads(p_list.stdout) if p_list.returncode == 0 else {}
    check(
        "1) omp plugin list --json 정상 종료 및 npm/marketplace 키 반환",
        p_list.returncode == 0 and isinstance(list_data.get("npm"), list) and isinstance(list_data.get("marketplace"), list),
        f"rc={p_list.returncode} out={p_list.stdout} err={p_list.stderr}",
    )

    # 2. omp plugin doctor --json 검증
    p_doc = sb.omp(["plugin", "doctor", "--json"], PROJECT_DIR, extra_env=iso_env)
    doc_data = json.loads(p_doc.stdout) if p_doc.returncode == 0 else []
    doc_names = {item.get("name") for item in doc_data if isinstance(item, dict)}
    check(
        "2) omp plugin doctor --json 정상 종료 및 플러그인 진단 항목 반환",
        p_doc.returncode == 0 and {"plugins_directory", "package_manifest", "node_modules"} <= doc_names,
        f"rc={p_doc.returncode} out={p_doc.stdout} err={p_doc.stderr}",
    )

    # 3. --plugin-dir 로컬 멀티 리소스 번들 로딩 검증 (skills, rules, commands, tools, .mcp.json)
    # 참고: --no-extensions를 함께 쓰면 플러그인 tools/*.ts 커스텀 도구까지 비활성화되므로
    # 플러그인 전체 리소스 검증은 .omp/가 없는 깨끗한 워크스페이스에서 --plugin-dir 단독으로 실행한다.
    clean_ws = sb.root / "clean-ws"
    clean_ws.mkdir()
    proc_plug, _, llm_plug = sb.run_scripted(
        [
            ("tool", "acme_probe", {"target": "staging"}),
            ("tool", "mcp__acme_kit_healthmcp_health", {"service": "billing"}),
            "PLUGIN-BUNDLE-DONE",
        ],
        "/acme-kit:audit billing",
        clean_ws,
        extra_args=["--plugin-dir", str(PLUGIN_DIR)],
        extra_env=iso_env,
    )
    reqs_plug = llm_plug.main_requests()
    sys_plug = llm_plug.message_text(reqs_plug[0]["messages"][0]) if reqs_plug else ""
    all_plug_txt = llm_plug.all_text()
    plug_results = llm_plug.tool_results()

    check(
        "3) --plugin-dir 실행 정상 종료 및 스킬(release-checklist)이 시스템 프롬프트에 등록됨",
        proc_plug.returncode == 0 and "release-checklist" in sys_plug,
        f"rc={proc_plug.returncode} err={proc_plug.stderr[-400:]}",
    )
    check(
        "4) --plugin-dir 의 alwaysApply 규칙(rules/acme-policy.md)이 시스템 프롬프트에 자동 주입됨",
        "[ACME-PLUGIN-RULE]" in sys_plug,
        sys_plug[:500],
    )
    check(
        "5) --plugin-dir 슬래시 커맨드(/acme-kit:audit)가 본문 확장되고 ${OMP_PLUGIN_ROOT}가 실제 경로로 치환됨",
        "[ACME-AUDIT-COMMAND]" in all_plug_txt and str(PLUGIN_DIR) in all_plug_txt,
        all_plug_txt[:500],
    )
    check(
        "6) --plugin-dir 커스텀 도구(tools/acme_probe.ts)와 번들 MCP(.mcp.json + ${OMP_PLUGIN_ROOT})가 모두 정상 실행됨",
        len(plug_results) >= 2
        and '"tool":"acme_probe"' in plug_results[0].replace(" ", "")
        and '"target":"staging"' in plug_results[0].replace(" ", "")
        and '"mcp":"healthmcp"' in plug_results[1].replace(" ", "")
        and '"service":"billing"' in plug_results[1].replace(" ", ""),
        f"results={plug_results}",
    )

    # 4. 확장 자동 발견 vs --no-extensions vs -e vs --trusted-extension 보안 상호작용 검증
    proc_auto, _, llm_auto = sb.run_scripted(
        [("tool", "project_auto_ping", {"msg": "discovered"}), "AUTO-DONE"],
        "auto discovery check",
        PROJECT_DIR,
        extra_env=iso_env,
    )
    sys_auto = llm_auto.message_text(llm_auto.main_requests()[0]["messages"][0]) if llm_auto.main_requests() else ""
    check(
        "7) 기본 모드에서 .omp/extensions/project-auto.ts 가 자동 발견·실행됨",
        proc_auto.returncode == 0
        and "[PROJECT-AUTO-EXT]" in sys_auto
        and any("PROJECT-AUTO:discovered" in r for r in llm_auto.tool_results()),
        f"rc={proc_auto.returncode} res={llm_auto.tool_results()}",
    )

    proc_noext, _, llm_noext = sb.run_scripted(
        [
            ("tool", "project_auto_ping", {"msg": "blocked"}),
            ("tool", "trusted_audit_ping", {"msg": "explicit"}),
            "NOEXT-DONE",
        ],
        "no-extensions with explicit -e",
        PROJECT_DIR,
        extra_args=["--no-extensions", "-e", str(TRUSTED_EXT)],
        extra_env=iso_env,
    )
    sys_noext = llm_noext.message_text(llm_noext.main_requests()[0]["messages"][0]) if llm_noext.main_requests() else ""
    res_noext = llm_noext.tool_results()
    check(
        "8) --no-extensions -e <file> 조합은 프로젝트 자동 발견을 차단하고 명시 -e 확장만 로드함",
        proc_noext.returncode == 0
        and "[PROJECT-AUTO-EXT]" not in sys_noext
        and "[TRUSTED-EXT]" in sys_noext
        and len(res_noext) >= 2
        and "not found" in res_noext[0]
        and "TRUSTED-EXT:explicit" in res_noext[1],
        f"res={res_noext}",
    )

    proc_trust, _, llm_trust = sb.run_scripted(
        [
            ("tool", "project_auto_ping", {"msg": "blocked"}),
            ("tool", "trusted_audit_ping", {"msg": "allowlisted"}),
            "TRUST-DONE",
        ],
        "trusted-extension allowlist check",
        PROJECT_DIR,
        extra_args=["--trusted-extension", str(TRUSTED_EXT)],
        extra_env=iso_env,
    )
    sys_trust = llm_trust.message_text(llm_trust.main_requests()[0]["messages"][0]) if llm_trust.main_requests() else ""
    res_trust = llm_trust.tool_results()
    check(
        "9) --trusted-extension <abs> 는 자동 발견을 자동 비활성화하고 화이트리스트 확장만 로드함",
        proc_trust.returncode == 0
        and "[PROJECT-AUTO-EXT]" not in sys_trust
        and "[TRUSTED-EXT]" in sys_trust
        and len(res_trust) >= 2
        and "not found" in res_trust[0]
        and "TRUSTED-EXT:allowlisted" in res_trust[1],
        f"res={res_trust}",
    )

    # 5. --trusted-extension 가드레일: 상대 경로 거부 + -e 혼용 거부
    p_rel = sb.omp(["-p", "--no-session", "--trusted-extension", "extra-ext/trusted-audit.ts", "hi"], PROJECT_DIR, extra_env=iso_env)
    p_mix = sb.omp(
        ["-p", "--no-session", "--trusted-extension", str(TRUSTED_EXT), "-e", str(TRUSTED_EXT), "hi"],
        PROJECT_DIR,
        extra_env=iso_env,
    )
    check(
        "10) --trusted-extension 보안 가드레일: 상대 경로(rc=2)와 -e 혼용(rc=2) 모두 CLI 시작 단계에서 거부됨",
        p_rel.returncode == 2
        and "absolute path" in p_rel.stderr
        and p_mix.returncode == 2
        and "cannot be combined" in p_mix.stderr,
        f"rel=({p_rel.returncode}, {p_rel.stderr.strip()[:160]}) mix=({p_mix.returncode}, {p_mix.stderr.strip()[:160]})",
    )

finish()
