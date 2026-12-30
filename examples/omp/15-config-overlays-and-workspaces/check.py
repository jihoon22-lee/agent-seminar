"""OMP-15 검증: 설정 계층(global/project/반복 --config), get/set/reset, --add-dir, AGENTS.md, --profile 격리."""
import json
import pathlib
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish, strip_ansi  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
OVERLAY_CI = HERE / "overlay-ci.yml"
OVERLAY_DEBUG = HERE / "overlay-debug.yml"

GLOBAL_CFG = """\
tui:
  motion: full
  tight: false
  titlePrefix: "[global] "
grep:
  contextBefore: 1
"""

with OmpSandbox("omp-15", config_yml=GLOBAL_CFG) as sb:
    # 1. --scope=global / --scope=project 격리 조회
    global_only = sb.config_list(HERE, ["--scope=global"])
    check(
        "1) --scope=global 은 전역 층 키만 반환 (tui.motion=full, grep.contextBefore=1)",
        global_only.get("tui.motion", {}).get("value") == "full"
        and global_only.get("grep.contextBefore", {}).get("value") == 1
        and "grep.contextAfter" not in global_only,
        str(global_only),
    )

    project_only = sb.config_list(HERE, ["--scope=project"])
    check(
        "2) --scope=project 는 .omp/config.yml 키만 반환 (reduced, contextAfter=2, extra)",
        project_only.get("tui.motion", {}).get("value") == "reduced"
        and project_only.get("tui.titlePrefix", {}).get("value") == "[proj] "
        and project_only.get("grep.contextAfter", {}).get("value") == 2
        and project_only.get("contextFiles.extra", {}).get("value") == ["AGENTS.local.md"]
        and "grep.contextBefore" not in project_only,
        str(project_only),
    )

    # 2. 병합 규칙: global < project
    merged = sb.config_list(HERE)
    check(
        "3) 병합 설정에서 project(reduced, [proj])가 global을 덮고 비중첩 키는 양쪽 유지",
        merged.get("tui.motion", {}).get("value") == "reduced"
        and merged.get("tui.titlePrefix", {}).get("value") == "[proj] "
        and merged.get("grep.contextBefore", {}).get("value") == 1
        and merged.get("grep.contextAfter", {}).get("value") == 2,
        str({k: merged.get(k, {}).get("value") for k in ("tui.motion", "tui.titlePrefix", "grep.contextBefore", "grep.contextAfter")}),
    )

    # 3. 반복 --config overlay1 --config overlay2 (오른쪽 오버레이 최우선)
    stacked = sb.config_list(HERE, ["--config", str(OVERLAY_CI), "--config", str(OVERLAY_DEBUG)])
    check(
        "4) 반복 --config: overlay-debug(motion=full, [debug])가 overlay-ci를 덮고 tight=true·contextBefore=3·contextAfter=2는 유지",
        stacked.get("tui.motion", {}).get("value") == "full"
        and stacked.get("tui.titlePrefix", {}).get("value") == "[debug] "
        and stacked.get("tui.tight", {}).get("value") is True
        and stacked.get("grep.contextBefore", {}).get("value") == 3
        and stacked.get("grep.contextAfter", {}).get("value") == 2,
        str({k: stacked.get(k, {}).get("value") for k in ("tui.motion", "tui.titlePrefix", "tui.tight", "grep.contextBefore", "grep.contextAfter")}),
    )

    # 4. omp config get (--json / --config) 및 set / reset 왕복
    get_json_proc = sb.omp(["config", "get", "tui.motion", "--json"], HERE)
    get_json = json.loads(get_json_proc.stdout) if get_json_proc.returncode == 0 else {}
    get_ov_proc = sb.omp(["config", "get", "tui.titlePrefix", "--config", str(OVERLAY_DEBUG)], HERE)
    check(
        "5) omp config get --json 및 --config 오버레이 단건 조회 정상",
        get_json_proc.returncode == 0
        and get_json.get("key") == "tui.motion"
        and get_json.get("value") == "reduced"
        and get_ov_proc.returncode == 0
        and get_ov_proc.stdout.strip() == "[debug]",
        f"json={get_json_proc.stdout[:200]} ov={get_ov_proc.stdout!r}",
    )

    set_proc = sb.omp(["config", "set", "grep.contextBefore", "5"], HERE)
    after_set = sb.omp(["config", "get", "grep.contextBefore"], HERE)
    reset_proc = sb.omp(["config", "reset", "grep.contextBefore"], HERE)
    after_reset = sb.omp(["config", "get", "grep.contextBefore"], HERE)
    check(
        "6) omp config set(5) -> get(5) -> reset -> get(기본값 0) 왕복 동작",
        set_proc.returncode == 0
        and after_set.stdout.strip() == "5"
        and reset_proc.returncode == 0
        and after_reset.stdout.strip() == "0",
        f"set={set_proc.stdout!r} after_set={after_set.stdout!r} reset={reset_proc.stdout!r} after_reset={after_reset.stdout!r}",
    )

    # 5. AGENTS.md + contextFiles.extra vs --no-context-files
    rs_default = sb.render_system(HERE)
    check(
        "7) 기본 render-system에 AGENTS.md 및 contextFiles.extra(AGENTS.local.md)가 모두 주입됨",
        "OMP15_PROJECT_POLICY" in rs_default and "OMP15_EXTRA_POLICY" in rs_default,
        f"has_main={'OMP15_PROJECT_POLICY' in rs_default}, has_extra={'OMP15_EXTRA_POLICY' in rs_default}",
    )

    rs_no_ctx = sb.render_system(HERE, ["--no-context-files"])
    check(
        "8) --no-context-files 지정 시 AGENTS.md와 AGENTS.local.md가 모두 제외됨",
        "OMP15_PROJECT_POLICY" not in rs_no_ctx and "OMP15_EXTRA_POLICY" not in rs_no_ctx,
        f"has_main={'OMP15_PROJECT_POLICY' in rs_no_ctx}, has_extra={'OMP15_EXTRA_POLICY' in rs_no_ctx}",
    )

    # 6. --add-dir 다중 워크스페이스 가시성 & 읽기 (모두 sb.root 내부 임시 디렉터리)
    dir_a = sb.root / "shared-handbook"
    dir_b = sb.root / "shared-schemas"
    dir_a.mkdir()
    dir_b.mkdir()
    handbook = dir_a / "runbook.md"
    handbook.write_text("SHARED_HANDBOOK_TOKEN_15: deploy with canary\n", encoding="utf-8")
    (dir_b / "order.schema.json").write_text('{"type":"object"}\n', encoding="utf-8")

    proc_add, _, llm_add = sb.run_scripted(
        [("tool", "read", {"path": str(handbook)}), "ADD-DIR-OK"],
        "공유 런북을 읽어줘",
        HERE,
        extra_args=["--add-dir", str(dir_a), "--add-dir", str(dir_b), "--tools", "read"],
    )
    sys_prompt = llm_add.main_requests()[0]["messages"][0]["content"] if llm_add.main_requests() else ""
    check(
        "9) 반복 --add-dir 두 경로가 <workspace-roots> 시스템 프롬프트에 등록되고 read 도구로 읽힘",
        proc_add.returncode == 0
        and "<workspace-roots>" in sys_prompt
        and str(dir_a) in sys_prompt
        and str(dir_b) in sys_prompt
        and any("SHARED_HANDBOOK_TOKEN_15" in r for r in llm_add.tool_results()),
        f"rc={proc_add.returncode} tool_res={llm_add.tool_results()}",
    )

    # 네거티브: render-system 서브커맨드는 --add-dir를 받지 않는다
    rs_bad = sb.omp(["render-system", "--add-dir", str(dir_a)], HERE)
    check(
        "10) [네거티브] omp render-system --add-dir 은 알 수 없는 옵션으로 거부됨 (세션 전용 플래그)",
        rs_bad.returncode != 0 and "Unknown option" in rs_bad.stderr,
        f"rc={rs_bad.returncode} stderr={rs_bad.stderr[:200]}",
    )

    # 7. PI_CODING_AGENT_DIR 격리 및 --profile / OMP_PROFILE 격리 (임시 HOME 사용)
    p_agent = sb.omp(["config", "path"], HERE)
    check(
        "11) PI_CODING_AGENT_DIR 환경변수가 omp config path를 샌드박스 경로로 격리함",
        p_agent.returncode == 0 and pathlib.Path(p_agent.stdout.strip()) == sb.agent_dir,
        f"stdout={p_agent.stdout!r} expected={sb.agent_dir}",
    )

    fake_home = sb.root / "fake-home"
    fake_home.mkdir()
    isolated_env = dict(sb.env)
    isolated_env["HOME"] = str(fake_home)
    isolated_env.pop("PI_CODING_AGENT_DIR", None)

    p_prof_cli = subprocess.run(
        [sb.bin, "--profile", "staging", "config", "path"],
        cwd=str(HERE),
        env=isolated_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
    )
    p_prof_env = subprocess.run(
        [sb.bin, "config", "path"],
        cwd=str(HERE),
        env={**isolated_env, "OMP_PROFILE": "qa"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
    )
    # PI_CODING_AGENT_DIR와 --profile을 함께 주면 --profile이 우선한다 (HOME/.omp/profiles/<name>/agent)
    p_prof_wins = subprocess.run(
        [sb.bin, "--profile", "staging", "config", "path"],
        cwd=str(HERE),
        env={**isolated_env, "PI_CODING_AGENT_DIR": str(sb.agent_dir)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        stdin=subprocess.DEVNULL,
    )
    expected_staging = fake_home / ".omp" / "profiles" / "staging" / "agent"
    expected_qa = fake_home / ".omp" / "profiles" / "qa" / "agent"
    check(
        "12) --profile staging / OMP_PROFILE=qa 격리 및 --profile이 PI_CODING_AGENT_DIR보다 우선함",
        p_prof_cli.returncode == 0
        and pathlib.Path(strip_ansi(p_prof_cli.stdout).strip()) == expected_staging
        and p_prof_env.returncode == 0
        and pathlib.Path(strip_ansi(p_prof_env.stdout).strip()) == expected_qa
        and p_prof_wins.returncode == 0
        and pathlib.Path(strip_ansi(p_prof_wins.stdout).strip()) == expected_staging,
        f"cli={p_prof_cli.stdout!r} env={p_prof_env.stdout!r} wins={p_prof_wins.stdout!r}",
    )

finish()
