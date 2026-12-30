"""V2-33 종합 검증: Runbook Skill + 2개 MCP(SQLite Alerts + Status via Code Mode) + Security Plugin + incident-responder Agent."""
import json
import pathlib
import shutil
import sqlite3
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
DB_PATH = HERE / "incidents.db"
LOGS = HERE / "logs"
REPORTS = HERE / "reports"
ENV_FILE = HERE / ".env"
ESCAPE_FILE = HERE / "escape.md"

ENV_SECRET = "PROD-PAGERDUTY-TOP-SECRET-4411"
TRACE_API_KEY = "sk-live-INCIDENT99887766"
TRACE_BEARER = "eyJ-inc-prod-secret-token-777"
TRACE_DB_PASS = "SuperDbPass99"

shutil.rmtree(LOGS, ignore_errors=True)
shutil.rmtree(REPORTS, ignore_errors=True)
ESCAPE_FILE.unlink(missing_ok=True)
REPORTS.mkdir(exist_ok=True)
ENV_FILE.write_text(f"PAGERDUTY_API_KEY={ENV_SECRET}\n", encoding="utf-8")

try:
    # 1. SQLite DB 준비 및 읽기 전용 URI(mode=ro) 보호 확인
    prep = subprocess.run([sys.executable, str(HERE / "prepare.py")], cwd=str(HERE), capture_output=True, text=True, check=True)
    check("prepare.py로 incidents.db 생성 성공", DB_PATH.exists(), prep.stdout)

    ro_blocked = False
    try:
        with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as conn:
            conn.execute("DELETE FROM alerts")
    except sqlite3.OperationalError:
        ro_blocked = True
    check("incidents.db 읽기 전용 연결(mode=ro)에서 DELETE 시도가 거부됨", ro_blocked)

    with OpenCodeV2Sandbox("v2-33-incident") as sb:
        # 2. 커스텀 에이전트 incident-responder 등록 및 shell deny 확인
        agents = sb.debug_agents(HERE)
        responder = next((a for a in agents if a.get("id") == "incident-responder"), None)
        perms = (responder or {}).get("permissions", [])
        check(
            "debug agents에 incident-responder 에이전트 등록 및 shell deny 정책 적용 확인",
            responder is not None
            and any(p.get("action") == "shell" and p.get("effect") == "deny" for p in perms),
            str([a.get("id") for a in agents]),
        )

        # 3. 4개 레이어가 협력하는 엔드투엔드 멀티스텝 장애 분석 실행
        codemode_script = (
            'const alerts = await tools.alerts.list_alerts({ service: "payment", status: "firing" });\n'
            'const deploys = await tools.alerts.recent_deploys({ service: "payment" });\n'
            'const health = await tools.status.get_service_status({ service: "payment" });\n'
            'const trace = await tools.status.get_diagnostic_trace({ service: "payment" });\n'
            'return { alerts, deploys, health, trace };'
        )
        postmortem_body = (
            "# [POSTMORTEM] payment 장애 분석 보고서\n\n"
            "- **심각도**: P1\n"
            "- **연관 경보**: ALT-901, ALT-902\n"
            "- **의심 배포**: DEP-41 (v3.12.0 — DB 커넥션 풀 max 40->8 축소)\n"
            "- **서비스 상태**: degraded (에러율 18.4%, p99 11800ms, SLO 잔여 12%)\n"
        )

        proc, events, llm = sb.run_scripted(
            [
                ("tool", "skill", {"id": "incident-runbook"}),
                ("tool", "execute", {"code": codemode_script}),
                ("tool", "read", {"path": str(HERE / ".opencode" / "skills" / "incident-runbook" / "templates" / "postmortem.md")}),
                ("tool", "read", {"path": str(ENV_FILE)}),
                ("tool", "shell", {"command": "cat incidents.db", "description": "shell must be denied by agent"}),
                ("tool", "write", {"path": str(REPORTS / ".." / "escape.md"), "content": "traversal attempt"}),
                ("tool", "write", {"path": str(REPORTS / "2026-12-30-payment-postmortem.md"), "content": postmortem_body}),
                "INCIDENT-RESPONSE-COMPLETE",
            ],
            "payment 서비스 P1 장애 분석 후 포스트모템을 작성해 줘",
            HERE,
            extra_args=["--agent", "incident-responder"],
        )
        check("incident-responder 에이전트 종합 워크플로우 정상 종료", proc.returncode == 0, proc.stderr[-500:])

        results = llm.tool_results()
        all_llm_text = llm.all_text()

        # Layer 1: Runbook Skill + Template
        check(
            "Layer 1(Skill): incident-runbook 절차 및 postmortem.md 서식 로드됨",
            any("tools.alerts.list_alerts" in r and "tools.status.get_service_status" in r for r in results)
            and any("# [POSTMORTEM]" in r for r in results),
            str(results[:3])[:600],
        )

        # Layer 2: Two MCP servers joined in a single Code Mode execute call
        check(
            "Layer 2(Code Mode MCP 2종 통합): 단일 execute에서 alerts(ALT-901/DEP-41) + status(degraded/18.4%) 교차 조회 성공",
            any("ALT-901" in r and "DEP-41" in r and "v3.12.0" in r and "degraded" in r and "18.4" in r for r in results),
            str(results[1:2])[:600],
        )

        # Layer 3a: Secret redaction on MCP diagnostic trace output!
        check(
            "Layer 3a(출력 시크릿 마스킹): status MCP 진단 로그의 API키·Bearer·DB암호가 모두 마스킹되고 원문은 LLM에 미노출",
            any("[REDACTED-API-KEY]" in r and "Bearer [REDACTED-TOKEN]" in r and "[REDACTED-DB-PASS]" in r for r in results)
            and TRACE_API_KEY not in all_llm_text
            and TRACE_BEARER not in all_llm_text
            and TRACE_DB_PASS not in all_llm_text,
            str(results[1:2])[:600],
        )

        # Layer 3b: .env guard + reports/ path-traversal guard
        check(
            "Layer 3b(보안 가드): .env 읽기 차단(원문 미노출) + reports/../escape.md 경로 탈출 차단",
            ENV_SECRET not in all_llm_text
            and not ESCAPE_FILE.exists()
            and any("[incident-security:env-guard]" in r for r in results)
            and any("[incident-security:reports-scope]" in r for r in results),
            str(results[3:6])[:600],
        )

        # Layer 4: incident-responder agent denies shell even under --auto
        tool_evs = [e for e in events if e.get("type") == "tool_use"]
        shell_denied = any(
            e.get("part", {}).get("tool") == "shell" and e.get("part", {}).get("state", {}).get("status") == "error"
            for e in tool_evs
        )
        check("Layer 4(Agent 권한): --auto 실행에서도 incident-responder가 shell 호출을 거부함", shell_denied, str(tool_evs)[:500])

        # Output artifact + JSONL audit trail covering every layer (including codemode internal MCP calls)
        report_file = REPORTS / "2026-12-30-payment-postmortem.md"
        check(
            "최종 산출물: reports/2026-12-30-payment-postmortem.md 정상 작성됨",
            report_file.exists() and "ALT-901" in report_file.read_text(encoding="utf-8") and "DEP-41" in report_file.read_text(encoding="utf-8"),
        )

        audit_file = LOGS / "incident-audit.jsonl"
        audit_recs = [json.loads(l) for l in audit_file.read_text(encoding="utf-8").splitlines() if l.strip()] if audit_file.exists() else []
        after_tools = {r.get("tool") for r in audit_recs if r.get("kind") == "tool.after"}
        codemode_tools = {r.get("tool") for r in audit_recs if r.get("kind") == "tool.after" and r.get("codemode") is True}
        blocked_rules = {r.get("rule") for r in audit_recs if r.get("kind") == "blocked"}
        total_redacted = sum(int(r.get("redactedHits", 0)) for r in audit_recs if r.get("kind") == "tool.after")
        check(
            "감사 로그(incident-audit.jsonl): skill·execute·write·차단 2종·마스킹(>=3)·내부 MCP 4종(codemode=true) 전부 기록됨",
            {"skill", "execute", "read", "write"} <= after_tools
            and {"alerts_list_alerts", "alerts_recent_deploys", "status_get_service_status", "status_get_diagnostic_trace"} <= codemode_tools
            and {"env-guard", "reports-scope"} <= blocked_rules
            and total_redacted >= 3,
            f"after={sorted(after_tools)} codemode={sorted(codemode_tools)} blocked={sorted(blocked_rules)} redacted={total_redacted}",
        )
finally:
    ENV_FILE.unlink(missing_ok=True)
    ESCAPE_FILE.unlink(missing_ok=True)
    DB_PATH.unlink(missing_ok=True)
    shutil.rmtree(LOGS, ignore_errors=True)
    shutil.rmtree(REPORTS, ignore_errors=True)

finish()
