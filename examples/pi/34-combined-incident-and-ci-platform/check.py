"""PI-34 검증: Pi 1.11.0 전 레이어(Trust·Settings·Skill·Prompt·Dual MCP Codemode·Extension Stack·Session/HTML Export) 통합 캡스톤."""
from __future__ import annotations

import base64
import json
import pathlib
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import PiSandbox, _parse_jsonl, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

CORRELATE_SCRIPT = """
const [errRes, rateRes, latRes] = await Promise.all([
  tools.mcp__logs__search_errors({ service: "payment-gateway" }),
  tools.mcp__metrics__get_error_rate({ service: "payment-gateway" }),
  tools.mcp__metrics__get_latency({ service: "payment-gateway" }),
]);
const errors = JSON.parse(errRes.content[0].text);
const traceRes = await tools.mcp__logs__get_trace({ trace_id: errors[0].trace_id });
return {
  incident: "INC-2042",
  topError: errors[0],
  trace: JSON.parse(traceRes.content[0].text),
  errorRate: JSON.parse(rateRes.content[0].text),
  latency: JSON.parse(latRes.content[0].text),
};
""".strip()


def html_contains_payload(html_text: str, needle: str) -> bool:
    if needle in html_text:
        return True
    for b64 in re.findall(r"[A-Za-z0-9+/]{80,}={0,2}", html_text):
        try:
            decoded = base64.b64decode(b64).decode("utf-8", errors="ignore")
            if needle in decoded:
                return True
        except Exception:
            pass
    return False


# ============================================================================
# 1. 신뢰 세션(--approve): 전 레이어 통합 장애 대응 플로우 + 영속 세션 + HTML 내보내기
# ============================================================================
with PiSandbox("pi-34-trusted") as sb, FakeLLM(
    script=[
        ("tool", "codemode", {"code": CORRELATE_SCRIPT}),
        ("tool", "read", {"path": ".env"}),
        ("tool", "bash", {"command": "rm -rf /var/log/payment"}),
        ("tool", "bash", {"command": 'echo "SHELL_CTX=$PI_TEAM_KIT_ENV"'}),
        ("tool", "read", {"path": ".env.example"}),
        "POSTMORTEM-READY INC-2042: payment-gateway p99=1840ms, trace=tr-9042, error_rate=14.8%",
    ]
) as llm:
    sb.write_models(llm.pi_models_json())
    sessions_dir = sb.root / "incident-sessions"
    sessions_dir.mkdir()
    audit_log_path = sb.root / "incident-audit.jsonl"

    proc = sb.pi(
        [
            "--agent-dir", str(sb.agent_dir),
            "--session-dir", str(sessions_dir),
            "--offline",
            "--approve",
            "--env-tier", "prod",
            "--name", "inc-2042-payment-gateway",
            "-p",
            "--mode", "json",
            "--model", "fake/echo",
            "/postmortem INC-2042 payment-gateway",
        ],
        HERE,
        extra_env={"PI_AUDIT_LOG_PATH": str(audit_log_path)},
        timeout=90,
    )
    events = _parse_jsonl(proc.stdout)
    reqs = llm.main_requests()
    req0 = reqs[0] if reqs else {}
    req0_blob = json.dumps(req0, ensure_ascii=False)
    tools_trusted = llm.tool_names(req0) if req0 else []
    results = llm.tool_results()
    all_llm_blob = llm.all_text()

    check(
        "신뢰 세션(--approve --env-tier prod) 정상 완주 및 다중 턴(6턴) 실행",
        proc.returncode == 0 and len(reqs) == 6,
        f"rc={proc.returncode} turns={len(reqs)} stderr={proc.stderr[-500:]}",
    )
    check(
        "settings.json defaultTools 적용: edit/write 비활성화 + grep/codemode 활성화(개별 MCP 스키마 비노출)",
        tools_trusted == ["bash", "codemode", "grep", "read"],
        f"tools_trusted={tools_trusted}",
    )
    check(
        "Prompt Template(/postmortem) + Skill(incident-triage) + before_agent_start(--env-tier prod) 모두 주입됨",
        "[POSTMORTEM-TEMPLATE] incident=INC-2042 service=payment-gateway" in req0_blob
        and "incident-triage" in req0_blob
        and "[INCIDENT-PLATFORM] env_tier=prod" in req0_blob,
        f"prompt={('[POSTMORTEM-TEMPLATE]' in req0_blob)} skill={('incident-triage' in req0_blob)} ctx={('[INCIDENT-PLATFORM] env_tier=prod' in req0_blob)}",
    )
    check(
        "Dual MCP(logs+metrics) 단일 codemode 턴 체이닝 성공: trace(tr-9042) + error_rate(14.8%) + latency(p99=1840ms) 상관 분석",
        any(
            "tr-9042" in r
            and "14.8" in r
            and "1840" in r
            and "card-processor-eu" in r
            for r in results
        ),
        str(results[:2])[:600],
    )
    check(
        "tool_result 재귀 마스킹: logs MCP 응답의 API 키·JWT 원문이 LLM 컨텍스트에서 완전 제거되고 치환 마커로 대체됨",
        "[REDACTED-API-KEY]" in all_llm_blob
        and "[REDACTED-JWT]" in all_llm_blob
        and "sk-live-ProdStripeKey987654" not in all_llm_blob
        and "DeadBeefSignature99" not in all_llm_blob,
        str(results[:1])[:600],
    )
    check(
        "tool_call 가드: .env 읽기 및 rm -rf 명령 차단 + 안전한 .env.example 읽기는 정상 허용",
        any("[incident-guard] .env" in r for r in results)
        and any("[incident-guard] 위험한 bash 명령 차단" in r for r in results)
        and any("PAYMENT_API_KEY=replace-with-vault-secret" in r for r in results),
        str(results)[:700],
    )
    check(
        "settings.json shellCommandPrefix 동작: bash 호출 시 PI_TEAM_KIT_ENV=incident-ops 자동 주입됨",
        any("SHELL_CTX=incident-ops" in r for r in results),
        str(results)[:700],
    )

    # 감사 로그(JSONL) 검증
    audit_entries = [
        json.loads(line)
        for line in audit_log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ] if audit_log_path.exists() else []
    blocked_entries = [e for e in audit_entries if e.get("phase") == "blocked"]
    redacted_entries = [e for e in audit_entries if e.get("phase") == "executed" and int(e.get("redactedCount", 0)) > 0]
    nested_mcp_entries = [e for e in audit_entries if e.get("parentToolCallId")]
    check(
        "JSONL 감사 로그: blocked(2건: read .env, bash rm -rf)·redactedCount>0·중첩 MCP parentToolCallId·envTier='prod' 모두 기록됨",
        len(blocked_entries) == 2
        and len(redacted_entries) >= 1
        and len(nested_mcp_entries) >= 4
        and all(e.get("envTier") == "prod" for e in audit_entries),
        f"total={len(audit_entries)} blocked={len(blocked_entries)} redacted={len(redacted_entries)} nested={len(nested_mcp_entries)}",
    )

    # 영속 세션 JSONL + --export 단일 HTML 장애 보고서 생성 검증
    session_files = sorted(sessions_dir.rglob("*.jsonl"))
    session_text = session_files[0].read_text(encoding="utf-8") if session_files else ""
    out_html = sb.root / "inc-2042-report.html"
    p_export = sb.pi(["--export", str(session_files[0]), str(out_html)], HERE) if session_files else None
    html_text = out_html.read_text(encoding="utf-8") if out_html.exists() else ""
    check(
        "영속 세션 JSONL 저장 + --export 단일 HTML 장애 보고서 생성 (원문 시크릿 0건 유출)",
        len(session_files) == 1
        and "POSTMORTEM-READY INC-2042" in session_text
        and "sk-live-ProdStripeKey987654" not in session_text
        and "DeadBeefSignature99" not in session_text
        and p_export is not None
        and p_export.returncode == 0
        and out_html.exists()
        and "<html" in html_text.lower()
        and html_contains_payload(html_text, "POSTMORTEM-READY INC-2042")
        and not html_contains_payload(html_text, "sk-live-ProdStripeKey987654")
        and not html_contains_payload(html_text, "DeadBeefSignature99"),
        f"sessions={len(session_files)} export_rc={getattr(p_export, 'returncode', None)} html_size={len(html_text)}",
    )

# ============================================================================
# 2. 미신뢰 세션(--no-approve): 프로젝트 키트 전면 차단 폴백 검증
# ============================================================================
with PiSandbox("pi-34-untrusted") as sb_un:
    proc_un, _, llm_un = sb_un.run_scripted(
        [
            ("tool", "bash", {"command": 'echo "SHELL_CTX=${PI_TEAM_KIT_ENV:-unset}"'}),
            "UNTRUSTED-OK",
        ],
        "/postmortem INC-2042 payment-gateway",
        HERE,
        approve=False,
    )
    req_un = llm_un.main_requests()[0] if llm_un.main_requests() else {}
    req_un_blob = json.dumps(req_un, ensure_ascii=False)
    tools_un = llm_un.tool_names(req_un) if req_un else []
    res_un = llm_un.tool_results()

    check(
        "Project Trust 폴백(--no-approve): defaultTools·shellCommandPrefix·MCP·Skill·Prompt·Extension이 일절 활성화되지 않음",
        proc_un.returncode == 0
        and tools_un == ["bash", "edit", "read", "write"]
        and "[POSTMORTEM-TEMPLATE]" not in req_un_blob
        and "incident-triage" not in req_un_blob
        and "[INCIDENT-PLATFORM]" not in req_un_blob
        and any("SHELL_CTX=unset" in r for r in res_un),
        f"rc={proc_un.returncode} tools_un={tools_un} res_un={res_un}",
    )

finish()
