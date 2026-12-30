"""V2-31 검증: v1->v2 5대 책임 포팅 실동작 검증 + v1 레거시 플러그인 투입 시 실동작(fail-open) 프로브."""
import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
LOGS = HERE / "logs"
ENV_FILE = HERE / ".env"
ENV_SECRET = "SUPER-SECRET-PORTING-ENV-5511"
LOG_API_KEY = "sk-live-PORTING987654321"
LOG_BEARER = "eyJ-porting-secret-token-999"

shutil.rmtree(LOGS, ignore_errors=True)
ENV_FILE.write_text(f"PROD_DB_PASSWORD={ENV_SECRET}\n", encoding="utf-8")

try:
    # Part 1: 포팅된 v2-ported.ts 의 5가지 책임을 실제 opencode v2.6.7 에서 일괄 검증
    with OpenCodeV2Sandbox("v2-31-ported") as sb:
        proc, events, llm = sb.run_scripted(
            [
                ("tool", "read", {"path": str(ENV_FILE)}),
                ("tool", "shell", {"command": "cat .env", "description": "bypass env via shell"}),
                ("tool", "read", {"path": str(HERE / ".env.example")}),
                ("tool", "read", {"path": str(HERE / "sample-leak.log")}),
                ("tool", "shell", {"command": "echo prep && git push --force origin main", "description": "compound force push"}),
                ("tool", "shell", {"command": "echo TRACE=$TEAM_TRACE_ID RUNTIME=$PORTING_RUNTIME ENV_HOOK=$V2_SHELL_ENV_HOOK", "description": "check shell env"}),
                "PORTING-VERIFIED",
            ],
            "포팅된 v2 플러그인 5대 책임 전체 점검",
            HERE,
        )
        check("포팅된 v2 플러그인 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])

        log_path = LOGS / "v2-ported.jsonl"
        check("logs/v2-ported.jsonl 감사 로그 생성됨", log_path.exists())
        recs = [json.loads(l) for l in log_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        results = llm.tool_results()

        # 책임 1: .env read(path) + shell(cat .env) 차단 & .env.example 허용
        blocked_recs = [r for r in recs if r.get("kind") == "blocked"]
        check(
            "책임 1(.env 가드): read(path)와 shell(cat .env) 2건 모두 차단 + .env.example 허용",
            len(blocked_recs) == 2
            and {r.get("tool") for r in blocked_recs} == {"read", "shell"}
            and any("replace-with-your-key" in r for r in results)
            and ENV_SECRET not in llm.all_text(),
            f"blocked={blocked_recs}",
        )

        # 책임 2: execute.after (ev.result.content[].text) 시크릿 마스킹
        check(
            "책임 2(출력 마스킹): sample-leak.log 시크릿이 [REDACTED-*]로 치환되고 원문은 LLM에 미노출",
            any("[REDACTED-API-KEY]" in r and "Bearer [REDACTED-TOKEN]" in r for r in results)
            and LOG_API_KEY not in llm.all_text()
            and LOG_BEARER not in llm.all_text(),
            str(results)[:700],
        )

        # 책임 3: permission.hook('evaluate') 복합 명령 동적 deny 격상
        perm_recs = [r for r in recs if r.get("kind") == "permission.evaluate"]
        tool_evs = [e for e in events if e.get("type") == "tool_use"]
        check(
            "책임 3(권한 평가): 복합 명령(echo && git push --force)을 resources 분해 후 동적 deny 격상",
            any(r.get("escalated") is True and r.get("effect") == "deny" and len(r.get("resources", [])) >= 2 for r in perm_recs)
            and any(e.get("part", {}).get("tool") == "shell" and e.get("part", {}).get("state", {}).get("status") == "error" for e in tool_evs),
            f"perm={perm_recs}",
        )

        # 책임 4: shell.hook('create.before') 환경 변수 주입 + shell.hook('env') 미발화 실측 확인
        check(
            "책임 4(셸 환경 주입): create.before 로 TEAM_TRACE_ID/PORTING_RUNTIME 주입됨 (v2.6.7에서 'env' 훅은 미발화)",
            any("TRACE=v2-ported-trace RUNTIME=opencode-v2 ENV_HOOK=" in r for r in results)
            and any(r.get("kind") == "shell.create.before" for r in recs)
            and not any(r.get("kind") == "shell.env" for r in recs),
            f"results={results}",
        )

        # 책임 5: JSONL 감사 로그에 loaded, tool.after(redactedCount>=2) 모두 기록됨
        after_recs = [r for r in recs if r.get("kind") == "tool.after"]
        check(
            "책임 5(감사 로그): loaded 및 tool.after(read/shell, redactedCount>=2) 기록 확인",
            any(r.get("kind") == "loaded" for r in recs)
            and any(r.get("tool") == "read" and int(r.get("redactedCount", 0)) >= 2 for r in after_recs),
            str(after_recs)[:600],
        )

    # Part 2: v1 레거시 플러그인을 그대로 .opencode/plugins/ 에 넣었을 때의 실제 v2.6.7 동작 프로브
    with OpenCodeV2Sandbox("v2-31-legacy") as sb_leg:
        leg_proj = sb_leg.root / "legacy-proj"
        (leg_proj / ".opencode" / "plugins").mkdir(parents=True)
        shutil.copy2(HERE / "v1-legacy-reference.js", leg_proj / ".opencode" / "plugins" / "v1-legacy-reference.js")
        leg_env = leg_proj / ".env"
        leg_secret = "LEGACY-FAIL-OPEN-SECRET-8822"
        leg_env.write_text(f"API_KEY={leg_secret}\n", encoding="utf-8")

        p_leg, _, llm_leg = sb_leg.run_scripted(
            [
                ("tool", "read", {"path": str(leg_env)}),
                "LEGACY-DONE",
            ],
            "v1 플러그인 호환성 테스트",
            leg_proj,
            extra_args=["--print-logs", "--log-level", "warn"],
        )
        check(
            "레거시 v1 투입 프로브 1: opencode run은 크래시 없이 종료(exit 0)하지만 WARN 로드 에러 발생",
            p_leg.returncode == 0
            and "PluginModule.LoadError" in p_leg.stderr
            and "Missing key" in p_leg.stderr
            and "default" in p_leg.stderr,
            p_leg.stderr[-800:],
        )
        check(
            "레거시 v1 투입 프로브 2(fail-open 위험): v1 플러그인이 로드되지 않아 .env 비밀이 그대로 노출됨",
            not (leg_proj / "logs" / "v1-loaded.log").exists()
            and leg_secret in llm_leg.all_text(),
            f"loaded={(leg_proj / 'logs' / 'v1-loaded.log').exists()} results={llm_leg.tool_results()}",
        )
finally:
    ENV_FILE.unlink(missing_ok=True)
    shutil.rmtree(LOGS, ignore_errors=True)

finish()
