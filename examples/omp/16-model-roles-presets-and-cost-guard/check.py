"""OMP-16 검증: modelRoles, modelPresets, --prewalk/--plan-yolo, --warn-cost/--max-cost(exit 3), toks, stats."""
import json
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import OmpSandbox, _parse_json, _parse_jsonl, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
SAMPLE_DOC = HERE / "sample-prompt.md"

GLOBAL_CFG = """\
modelRoles:
  default: fake/main-model
  smol: fake/smol-model
  slow: fake/slow-model
  plan: fake/plan-model
  commit: fake/commit-model
modelPresets:
  fast-ci:
    modelRoles:
      default: fake/smol-model
      smol: fake/smol-model
    defaultThinkingLevel: low
  deep-arch:
    modelRoles:
      default: fake/slow-model
      plan: fake/plan-model
    defaultThinkingLevel: high
  broken-preset:
    default: fake/smol-model
"""


def multi_models_yml(base_url: str) -> str:
    """FakeLLM(10 prompt + 3 completion = 13 tokens/turn)으로 결정적 비용($0.13/turn)을 내는 다중 모델 정의."""
    return f"""\
providers:
  fake:
    baseUrl: {base_url}
    apiKey: demo-key
    api: openai-completions
    models:
      - id: main-model
        name: main-model
        reasoning: true
        contextWindow: 128000
        maxTokens: 8192
        cost:
          input: 10000
          output: 10000
          cacheRead: 0
          cacheWrite: 0
      - id: smol-model
        name: smol-model
        reasoning: true
        contextWindow: 128000
        maxTokens: 8192
        cost:
          input: 100
          output: 100
          cacheRead: 0
          cacheWrite: 0
      - id: slow-model
        name: slow-model
        reasoning: true
        contextWindow: 128000
        maxTokens: 8192
        cost:
          input: 20000
          output: 20000
          cacheRead: 0
          cacheWrite: 0
      - id: plan-model
        name: plan-model
        reasoning: true
        contextWindow: 128000
        maxTokens: 8192
      - id: commit-model
        name: commit-model
        contextWindow: 128000
        maxTokens: 8192
"""


BASE_FLAGS = [
    "-p",
    "--mode", "json",
    "--no-lsp",
    "--no-title",
    "--no-judge",
    "--no-spotlight",
    "--offline",
]

with OmpSandbox("omp-16", config_yml=GLOBAL_CFG) as sb:
    ws = sb.root / "workspace"
    ws.mkdir()
    (ws / "notes.txt").write_text("budget check fixture\n", encoding="utf-8")

    # 1. modelRoles & modelPresets 설정 로딩
    cfg_all = sb.config_list(HERE)
    roles = cfg_all.get("modelRoles", {}).get("value", {})
    presets = cfg_all.get("modelPresets", {}).get("value", {})
    check(
        "1) modelRoles 5개 역할(default/smol/slow/plan/commit)과 modelPresets가 로드됨",
        roles == {
            "default": "fake/main-model",
            "smol": "fake/smol-model",
            "slow": "fake/slow-model",
            "plan": "fake/plan-model",
            "commit": "fake/commit-model",
        }
        and {"fast-ci", "deep-arch"} <= set(presets),
        f"roles={roles} presets={list(presets)}",
    )

    # 2. 프로젝트 .omp/config.yml의 thinkingBudgets / prewalk.into / session cost guard 반영
    check(
        "2) 프로젝트 설정의 thinkingBudgets(low=1500, high=12000), prewalk.into=@smol, session.warnCost/maxCost 반영",
        cfg_all.get("thinkingBudgets.low", {}).get("value") == 1500
        and cfg_all.get("thinkingBudgets.high", {}).get("value") == 12000
        and cfg_all.get("prewalk.into", {}).get("value") == "@smol"
        and cfg_all.get("session.warnCost", {}).get("value") == 0.05
        and cfg_all.get("session.maxCost", {}).get("value") == 0.5,
        str({k: cfg_all.get(k, {}).get("value") for k in ("thinkingBudgets.low", "thinkingBudgets.high", "prewalk.into", "session.warnCost", "session.maxCost")}),
    )

    with FakeLLM() as llm:
        sb.write_models(multi_models_yml(llm.base_url))

        # 3. --preset fast-ci: smol-model + defaultThinkingLevel=low
        llm.script = ["FAST-CI-OK"]
        llm.requests.clear()
        p_fast = sb.omp([*BASE_FLAGS, "--no-session", "--tools", "read", "--preset", "fast-ci", "check fast preset"], ws)
        r_fast = llm.main_requests()[0] if llm.main_requests() else {}
        check(
            "3) --preset fast-ci -> smol-model 및 reasoning_effort=low 라우팅",
            p_fast.returncode == 0
            and r_fast.get("model") == "smol-model"
            and r_fast.get("reasoning_effort") == "low",
            f"rc={p_fast.returncode} model={r_fast.get('model')} effort={r_fast.get('reasoning_effort')} err={p_fast.stderr[:200]}",
        )

        # 4. --preset deep-arch --thinking high -> slow-model + reasoning_effort=high
        llm.script = ["DEEP-ARCH-OK"]
        llm.requests.clear()
        p_deep = sb.omp(
            [*BASE_FLAGS, "--no-session", "--tools", "read", "--preset", "deep-arch", "--thinking", "high", "check deep preset"],
            ws,
        )
        r_deep = llm.main_requests()[0] if llm.main_requests() else {}
        check(
            "4) --preset deep-arch --thinking high -> slow-model 및 reasoning_effort=high 라우팅",
            p_deep.returncode == 0
            and r_deep.get("model") == "slow-model"
            and r_deep.get("reasoning_effort") == "high",
            f"rc={p_deep.returncode} model={r_deep.get('model')} effort={r_deep.get('reasoning_effort')}",
        )

        # 5. [네거티브] modelRoles 중첩 매핑이 빠진 잘못된 프리셋은 즉시 실패
        p_bad_preset = sb.omp([*BASE_FLAGS, "--no-session", "--tools", "read", "--preset", "broken-preset", "hi"], ws)
        check(
            "5) [네거티브] modelRoles가 없는 잘못된 프리셋 지정 시 비정상 종료 + 원인 메시지 출력",
            p_bad_preset.returncode != 0 and "modelRoles" in p_bad_preset.stderr,
            f"rc={p_bad_preset.returncode} stderr={p_bad_preset.stderr[:250]}",
        )

        # 6. --smol / --slow / --plan / --max-time CLI 플래그 조합 수용 확인
        llm.script = ["ROLE-FLAGS-OK"]
        llm.requests.clear()
        p_roles = sb.omp(
            [
                *BASE_FLAGS,
                "--no-session",
                "--tools", "read",
                "--smol", "fake/smol-model",
                "--slow", "fake/slow-model",
                "--plan", "fake/plan-model",
                "--max-time", "60",
                "verify role flags",
            ],
            ws,
        )
        check(
            "6) --smol / --slow / --plan / --max-time CLI 플래그 조합 정상 실행",
            p_roles.returncode == 0 and len(llm.main_requests()) == 1,
            f"rc={p_roles.returncode} stderr={p_roles.stderr[:200]}",
        )

        # 7. --prewalk: todo init 후 첫 write 실행 직후 다음 턴부터 smol-model로 자동 전환!
        llm.script = [
            ("tool", "todo", {"op": "init", "items": ["Write generated artifact"]}),
            ("tool", "write", {"path": "prewalk-out.txt", "content": "ok\n"}),
            "PREWALK-SWITCHED-OK",
        ]
        llm.requests.clear()
        p_pw = sb.omp(
            [
                *BASE_FLAGS,
                "--no-session",
                "--tools", "read,write,todo",
                "--prewalk",
                "--prewalk-into", "fake/smol-model",
                "plan then implement",
            ],
            ws,
        )
        pw_models = [r.get("model") for r in llm.main_requests()]
        check(
            "7) --prewalk: todo(init) + 첫 write 이후 자동으로 main-model -> smol-model 전환",
            p_pw.returncode == 0 and pw_models == ["main-model", "main-model", "smol-model"],
            f"rc={p_pw.returncode} models={pw_models}",
        )

        # 8. --no-prewalk: 설정에 prewalk.enabled: true가 있어도 CLI --no-prewalk가 전환을 비활성화
        sb.write_config(GLOBAL_CFG + "\nprewalk:\n  enabled: true\n  into: fake/smol-model\n")
        llm.script = [
            ("tool", "todo", {"op": "init", "items": ["Write second artifact"]}),
            ("tool", "write", {"path": "no-prewalk-out.txt", "content": "ok2\n"}),
            "NO-PREWALK-OK",
        ]
        llm.requests.clear()
        p_nopw = sb.omp(
            [*BASE_FLAGS, "--no-session", "--tools", "read,write,todo", "--no-prewalk", "stay on main model"],
            ws,
        )
        nopw_models = [r.get("model") for r in llm.main_requests()]
        check(
            "8) --no-prewalk: prewalk.enabled=true 설정을 덮어써 전 턴 main-model 유지",
            p_nopw.returncode == 0 and nopw_models == ["main-model", "main-model", "main-model"],
            f"rc={p_nopw.returncode} models={nopw_models}",
        )
        sb.write_config(GLOBAL_CFG)

        # 9. --plan-yolo: 시작 시 읽기 전용 플랜 모드 강제 -> 작업 트리 write 차단
        llm.script = [
            ("tool", "write", {"path": "blocked-in-plan.txt", "content": "nope"}),
            "PLAN-YOLO-READONLY-OK",
        ]
        llm.requests.clear()
        p_yolo = sb.omp(
            [*BASE_FLAGS, "--no-session", "--tools", "read,write", "--plan-yolo", "--plan-yolo-into", "fake/smol-model", "draft plan"],
            ws,
        )
        check(
            "9) --plan-yolo: 시작 시 읽기 전용 플랜 모드로 작업 트리 write 차단 (파일 미생성)",
            p_yolo.returncode == 0
            and any("read-only" in r.lower() for r in llm.tool_results())
            and not (ws / "blocked-in-plan.txt").exists(),
            f"rc={p_yolo.returncode} res={llm.tool_results()}",
        )

        # 10. --warn-cost 0.05 --max-cost 0.50: 1턴($0.13)에 경고 notice 이벤트만 발행하고 정상 종료(rc=0)
        llm.script = [("tool", "read", {"path": "notes.txt"}), "WARN-ONLY-OK"]
        llm.requests.clear()
        p_warn = sb.omp(
            [*BASE_FLAGS, "--no-session", "--tools", "read", "--warn-cost", "0.05", "--max-cost", "0.50", "trigger warn cost"],
            ws,
        )
        warn_events = _parse_jsonl(p_warn.stdout)
        cost_notices = [
            e for e in warn_events
            if e.get("type") == "notice" and e.get("source") == "cost-gate" and e.get("level") == "warning"
        ]
        check(
            "10) --warn-cost(0.05) 초과 + --max-cost(0.50) 미만 -> rc=0 유지하며 cost-gate 경고 이벤트 발행",
            p_warn.returncode == 0 and len(cost_notices) == 1 and "$0.13" in cost_notices[0].get("message", ""),
            f"rc={p_warn.returncode} notices={cost_notices}",
        )

        # 11. --max-cost 0.10: 1턴($0.13) 직후 요청 중단 및 종료 코드 3 반환 (+ 세션 저장해 stats 검증에 활용)
        llm.script = [
            ("tool", "read", {"path": "notes.txt"}),
            ("tool", "read", {"path": "notes.txt"}),
            "SHOULD-NEVER-REACH",
        ]
        llm.requests.clear()
        p_max = sb.omp(
            [*BASE_FLAGS, "--tools", "read", "--warn-cost", "0.05", "--max-cost", "0.10", "trigger max cost"],
            ws,
        )
        check(
            "11) --max-cost(0.10) 초과 -> 추가 턴 차단(1회 요청) 후 print mode exit code 3 반환",
            p_max.returncode == 3 and len(llm.main_requests()) == 1,
            f"rc={p_max.returncode} reqs={len(llm.main_requests())} stderr={p_max.stderr[:200]}",
        )

    # 12. omp toks --json 다중 토크나이저 + omp stats --summary / --json 집계 확인
    # 주의: omp stats는 PI_CODING_AGENT_DIR가 아니라 $HOME/.omp/stats.db를 쓰므로 임시 HOME으로 완전 격리한다.
    stats_home = sb.root / "stats-home"
    stats_home.mkdir()
    stats_env = {"HOME": str(stats_home)}

    toks_proc = sb.omp(["toks", "--json", str(SAMPLE_DOC)], HERE)
    toks_data = _parse_json(toks_proc.stdout, toks_proc.stderr) if toks_proc.returncode == 0 else {}
    enc_map = {e["encoding"]: e["tokens"] for e in toks_data.get("encodings", [])}

    stats_sum = sb.omp(["stats", "--summary"], ws, extra_env=stats_env)
    stats_json_proc = sb.omp(["stats", "--json"], ws, extra_env=stats_env)
    stats_data = _parse_json(stats_json_proc.stdout, stats_json_proc.stderr) if stats_json_proc.returncode == 0 else {}
    overall = stats_data.get("overall", {})

    check(
        "12) omp toks --json(OpenAI/Claude/Qwen 다중 토크나이저) 및 omp stats --summary/--json(요청 1건, $0.13) 확인",
        toks_proc.returncode == 0
        and {"O200kBase", "Cl100kBase", "ClaudeV3", "ClaudeV5", "Qwen3"} <= set(enc_map)
        and all(v > 0 for v in enc_map.values())
        and stats_sum.returncode == 0
        and "main-model" in stats_sum.stdout
        and "$0.130" in stats_sum.stdout
        and stats_json_proc.returncode == 0
        and overall.get("totalRequests") == 1
        and overall.get("totalInputTokens") == 10
        and overall.get("totalOutputTokens") == 3
        and abs(float(overall.get("totalCost", 0)) - 0.13) < 1e-6,
        f"enc={list(enc_map)[:6]} stats_overall={overall}",
    )

finish()
