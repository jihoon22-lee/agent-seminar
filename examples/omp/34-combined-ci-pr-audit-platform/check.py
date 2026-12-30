"""OMP-34 검증: omp 19.8.11 전 레이어 통합 CI/PR 감사 & 인시던트 대응 캡스톤 플랫폼."""
from __future__ import annotations

import json
import pathlib
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import OmpSandbox, _parse_jsonl, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
RAW_API_KEY = "sk-live-CiLeak99887766"
RAW_JWT_FRAG = "secretpayload.sig123456"


def git(cwd: pathlib.Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


with OmpSandbox("omp-34") as sb:
    # 1. 샌드박스 내부에 완전 격리된 임시 Git 워크스페이스 복사본 구성 (저장소에 잔여 파일 0개 보장)
    ws = sb.root / "pr-workspace"
    shutil.copytree(HERE, ws, ignore=shutil.ignore_patterns("__pycache__", "logs", "*.pyc"))
    assert git(ws, "init", "-b", "main").returncode == 0
    assert git(ws, "config", "user.email", "ci-bot@example.com").returncode == 0
    assert git(ws, "config", "user.name", "CI Bot").returncode == 0
    assert git(ws, "add", ".").returncode == 0
    assert git(ws, "commit", "-m", "base PR snapshot").returncode == 0
    # gitGuard 차단을 실증하기 위해 추적 파일에 미커밋 변경 추가
    (ws / ".env.example").write_text("SERVICE_ENV=ci-pr-audit\nAPI_KEY=replace-with-vault-secret\n# dirty\n", encoding="utf-8")

    # 1) config.yml + --config ci-overlay.yml 오버레이 검증
    base_cfg = sb.config_list(ws)
    over_cfg = sb.config_list(ws, ["--config", str(ws / "ci-overlay.yml")])
    check(
        "1) config.yml(bash.gitGuard=true, bashInterceptor=false) + --config ci-overlay.yml(bashInterceptor=true) 정상 병합",
        base_cfg.get("bash.gitGuard", {}).get("value") is True
        and base_cfg.get("bashInterceptor.enabled", {}).get("value") is False
        and over_cfg.get("bashInterceptor.enabled", {}).get("value") is True
        and over_cfg.get("task.maxConcurrency", {}).get("value") == 4,
        f"base_interceptor={base_cfg.get('bashInterceptor.enabled')}, over={over_cfg.get('bashInterceptor.enabled')}",
    )

    # 2) Tree-sitter astCondition TTSR 스캔: 실제 eval(expr)만 포착하고 주석·문자열은 오탐 0건
    scan = sb.ttsr_scan(ws, [str(ws / "pr_fixture")])
    matched_files = [f.get("filePath", "") for f in scan.get("files", [])]
    ast_hits = [
        m
        for f in scan.get("files", [])
        for m in f.get("matches", [])
        if m.get("name") == "no-unsafe-eval-ast" and "eval($$$ARGS)" in m.get("matched", {}).get("ast", [])
    ]
    check(
        "2) Tree-sitter astCondition TTSR 스캔: unsafe_handler.ts만 포착하고 clean_utils.ts(주석·문자열) 오탐 0건",
        scan.get("summary", {}).get("matchedFiles") == 1
        and len(ast_hits) == 1
        and any("unsafe_handler.ts" in p for p in matched_files)
        and all("clean_utils.ts" not in p for p in matched_files),
        json.dumps(scan, ensure_ascii=False)[:500],
    )

    # 3) 도메인 스킬(pr-audit) + Dual MCP 등록 확인 (pr_ci & deploy_ops)
    rs_prompt = sb.render_system(ws, ["-p"])
    tool_prompts = sb.render_system(ws, ["--tool-prompts"])
    check(
        "3) 도메인 스킬(pr-audit)과 Dual MCP 서버(pr_ci, deploy_ops)가 기본 탐색에 모두 등록됨",
        "pr-audit" in rs_prompt
        and "mcp__pr_ci_get_ci_logs" in tool_prompts
        and "mcp__deploy_ops_trigger_deploy" in tool_prompts,
        f"skill={'pr-audit' in rs_prompt} pr_ci={'mcp__pr_ci_get_ci_logs' in tool_prompts} deploy={'mcp__deploy_ops_trigger_deploy' in tool_prompts}",
    )

    # 4) 통합 CI/PR 감사 실행 (영속 세션 + CI 오버레이 + --only-mcp pr_ci + 확장 스택 + strict --output-schema)
    session_dir = sb.root / "sessions"
    session_dir.mkdir()
    audit_log = sb.root / "logs" / "ci-audit.jsonl"
    ext_path = ws / "extensions" / "ci-audit-guard.ts"
    schema_path = ws / "pr-verdict.schema.json"
    ci_overlay = ws / "ci-overlay.yml"
    run_env = {"OMP_CI_AUDIT_LOG": str(audit_log)}

    verdict_payload = {
        "verdict": "block",
        "pr_number": 42,
        "ast_violations": 1,
        "secrets_redacted": 2,
        "summary": "Blocked PR #42 due to eval() AST violation and leaked CI secrets (redacted).",
    }

    with FakeLLM(
        script=[
            ("tool", "mcp__pr_ci_get_ci_logs", {"pr_number": 42}),
            ("tool", "read", {"path": ".env"}),
            ("tool", "bash", {"command": "cat .env.example"}),
            ("tool", "bash", {"command": "git reset --hard"}),
            ("tool", "read", {"path": ".env.example"}),
            ("tool", "yield", {"data": verdict_payload}),
            "CI-PR-AUDIT-COMPLETED",
        ]
    ) as llm_ok:
        sb.write_models(llm_ok.omp_models_yml())
        proc_ok = sb.omp(
            [
                "-p",
                "--mode",
                "json",
                "--session-dir",
                str(session_dir),
                "--no-lsp",
                "--no-title",
                "--no-judge",
                "--no-spotlight",
                "--offline",
                "--model",
                "fake/echo",
                "--config",
                str(ci_overlay),
                "--only-mcp",
                "pr_ci",
                "-e",
                str(ext_path),
                "--output-schema",
                str(schema_path),
                "--output-schema-mode",
                "strict",
                "PR #42 보안·CI 감사를 수행하고 스키마에 맞는 최종 판정을 제출해 줘",
            ],
            ws,
            extra_env=run_env,
            timeout=90,
        )
        events_ok = _parse_jsonl(proc_ok.stdout)
        reqs_ok = llm_ok.main_requests()
        sys_ok = llm_ok.message_text(reqs_ok[0]["messages"][0]) if reqs_ok else ""
        results_ok = llm_ok.tool_results()
        all_llm_txt = llm_ok.all_text()

    # agent_end의 yielded:true는 exit 4로 끝난 실행에도 붙으므로, 제출된 판정 자체를 확인한다.
    verdicts = [m["details"].get("data") for e in events_ok if e.get("type") == "agent_end"
                for m in e.get("messages", []) if m.get("toolName") == "yield" and m.get("details")]
    check(
        "4) 통합 CI/PR 감사 세션 정상 종료(rc=0) 및 5단계 도구 실행 + 최종 yield 제출 완료",
        proc_ok.returncode == 0 and len(results_ok) >= 5 and len(verdicts) == 1,
        f"rc={proc_ok.returncode} res_count={len(results_ok)} verdicts={len(verdicts)} stderr={proc_ok.stderr[-400:]}",
    )

    check(
        "5) --only-mcp pr_ci 격리 & before_agent_start 동적 주입: pr_ci만 로드, deploy_ops 제외, [CI-PR-AUDIT-ENV] 주입",
        "[CI-PR-AUDIT-ENV]" in sys_ok
        and "mcp__pr_ci_get_ci_logs" in sys_ok
        and "mcp__deploy_ops_trigger_deploy" not in sys_ok
        and "mcp__deploy_ops_trigger_deploy" not in all_llm_txt,
        f"env={'[CI-PR-AUDIT-ENV]' in sys_ok} pr_ci={'mcp__pr_ci_get_ci_logs' in sys_ok} deploy={'mcp__deploy_ops_trigger_deploy' in sys_ok}",
    )

    check(
        "6) tool_result 재귀 시크릿 마스킹: CI 로그 원문 시크릿 0건 노출, [REDACTED-API-KEY]/[REDACTED-JWT] 치환 확인",
        len(results_ok) >= 1
        and "[REDACTED-API-KEY]" in results_ok[0]
        and "[REDACTED-JWT]" in results_ok[0]
        and RAW_API_KEY not in all_llm_txt
        and RAW_JWT_FRAG not in all_llm_txt,
        f"res0={results_ok[0][:300] if results_ok else ''}",
    )

    check(
        "7) 3중 런타임 가드 동시 작동: 확장 .env 차단 + bashInterceptor cat 차단 + bash.gitGuard git reset --hard 차단 + .env.example 허용",
        len(results_ok) >= 5
        and "[ci-audit-guard]" in results_ok[1]
        and "Use the `read` tool instead of cat" in results_ok[2]
        and "git reset is blocked" in results_ok[3]
        and "SERVICE_ENV=ci-pr-audit" in results_ok[4],
        f"r1={results_ok[1][:120] if len(results_ok)>1 else ''}\n"
        f"r2={results_ok[2][:120] if len(results_ok)>2 else ''}\n"
        f"r3={results_ok[3][:120] if len(results_ok)>3 else ''}\n"
        f"r4={results_ok[4][:120] if len(results_ok)>4 else ''}",
    )

    # 8) pi.events JSONL 감사 로그 검증
    audit_entries = (
        [json.loads(line) for line in audit_log.read_text(encoding="utf-8").splitlines() if line.strip()]
        if audit_log.exists()
        else []
    )
    has_blocked = any(e.get("phase") == "blocked" and e.get("toolName") == "read" for e in audit_entries)
    has_redacted = any(
        e.get("phase") == "executed" and e.get("toolName") == "mcp__pr_ci_get_ci_logs" and int(e.get("redactedCount", 0)) >= 2
        for e in audit_entries
    )
    check(
        "8) pi.events JSONL 감사 로그에 .env 차단(blocked)과 MCP 시크릿 마스킹 건수(redactedCount>=2) 기록됨",
        audit_log.exists() and has_blocked and has_redacted,
        f"entries={audit_entries[:6]}",
    )

    # 9) --output-schema strict PASS 검증 (제출된 구조화 JSON 판정)
    check(
        "9) --output-schema strict PASS: JSONL에서 검증된 PR 판정(verdict=block, ast_violations=1)을 꺼낼 수 있음",
        len(verdicts) == 1
        and verdicts[0].get("verdict") == "block"
        and verdicts[0].get("ast_violations") == 1
        and "Blocked PR #42" in json.dumps(verdicts[0]),
        f"verdicts={verdicts}",
    )

    # 10) --output-schema strict FAIL 검증 (yield 누락 시 exit 4)
    proc_bad, _, _ = sb.run_scripted(
        ["스키마를 무시하고 일반 텍스트로만 응답합니다."],
        "PR #42 판정 제출",
        ws,
        extra_args=[
            "--no-tools",
            "--output-schema",
            str(schema_path),
            "--output-schema-mode",
            "strict",
        ],
    )
    check(
        "10) --output-schema strict FAIL: yield 없이 텍스트만 반환하면 정확히 exit 4로 CI 게이트 실패 처리",
        proc_bad.returncode == 4,
        f"rc={proc_bad.returncode} stderr={proc_bad.stderr[-300:]}",
    )

    # 11) 영속 세션 JSONL + omp --export 독립 HTML 감사 보고서 생성 및 원문 시크릿 0건 유출 검증
    import base64, re
    sessions = sorted(session_dir.rglob("*.jsonl"))
    report_html = sb.root / "ci-pr-42-audit-report.html"
    p_export = sb.omp(["--export", str(sessions[0]), str(report_html)], ws) if sessions else None
    sess_txt = sessions[0].read_text(encoding="utf-8", errors="replace") if sessions else ""
    html_txt = report_html.read_text(encoding="utf-8", errors="replace") if report_html.exists() else ""
    m_b64 = re.search(r'<script[^>]*id="session-data"[^>]*>\s*([^<]+?)\s*</script>', html_txt)
    decoded_html = base64.b64decode(m_b64.group(1)).decode("utf-8", errors="replace") if m_b64 else html_txt
    check(
        "11) 영속 세션 + --export 독립 HTML 보고서 생성 성공 및 세션·HTML(디코드 포함) 양쪽 모두 원문 시크릿 0건 유출",
        bool(sessions)
        and p_export is not None
        and p_export.returncode == 0
        and report_html.exists()
        and len(html_txt) > 1000
        and "[REDACTED-API-KEY]" in sess_txt
        and "[REDACTED-API-KEY]" in decoded_html
        and RAW_API_KEY not in sess_txt
        and RAW_JWT_FRAG not in sess_txt
        and RAW_API_KEY not in html_txt
        and RAW_JWT_FRAG not in html_txt
        and RAW_API_KEY not in decoded_html
        and RAW_JWT_FRAG not in decoded_html,
        f"sessions={len(sessions)} export_rc={p_export.returncode if p_export else None} html_len={len(html_txt)} has_b64={bool(m_b64)}",
    )

finish()
