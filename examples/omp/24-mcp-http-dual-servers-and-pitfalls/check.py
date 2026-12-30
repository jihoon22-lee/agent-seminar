"""OMP-24 검증: 이중 stdio MCP(읽기 전용 SQLite + 안전 CLI 래퍼), Bearer 인증 Streamable HTTP MCP, 거버넌스(--only-mcp/allowedServers/enableProjectConfig), 장애 격리 및 isError:true 복구."""
from __future__ import annotations

import json
import pathlib
import sqlite3
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import http_auth_mcp  # noqa: E402
import seed_db  # noqa: E402
import tickets_mcp  # noqa: E402


def rpc_call(script: pathlib.Path, calls: list[dict], env: dict[str, str] | None = None) -> list[dict]:
    payload = "\n".join(json.dumps(c, ensure_ascii=False) for c in calls) + "\n"
    proc = subprocess.run(
        [sys.executable, str(script)],
        input=payload,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=15,
        check=False,
    )
    return [json.loads(line) for line in proc.stdout.splitlines() if line.strip().startswith("{")]


# =========================================================================
# 1. 안전 CLI 래퍼 MCP 정적·동적 보안 검증 (shell=False + 입력 주입 차단)
# =========================================================================
lint_src = (HERE / "lint_cli_mcp.py").read_text(encoding="utf-8")
lint_resps = rpc_call(
    HERE / "lint_cli_mcp.py",
    [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "scan_file", "arguments": {"file": "--help"}}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "scan_file", "arguments": {"file": "../../etc/passwd"}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "scan_file", "arguments": {"file": "services/payment.py; echo PWNED"}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "scan_file", "arguments": {"file": "services/payment.py"}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "scan_file", "arguments": {"file": "services/gateway.py"}}},
    ],
)
by_id = {r["id"]: r["result"] for r in lint_resps if "result" in r}
pay_sc = by_id.get(4, {}).get("structuredContent") or {}
gw_sc = by_id.get(5, {}).get("structuredContent") or {}
check(
    "1) lint_cli_mcp.py 보안 방어: shell=True 부재, --옵션·../탈출·;주입 모두 isError:true 차단, payment.py(2건)/gateway.py(0건) 정상 분석",
    "shell=True" not in lint_src
    and by_id.get(1, {}).get("isError") is True
    and by_id.get(2, {}).get("isError") is True
    and by_id.get(3, {}).get("isError") is True
    and pay_sc.get("finding_count") == 2
    and {f["rule"] for f in pay_sc.get("findings", [])} == {"NO-TIMEOUT", "BARE-EXCEPT"}
    and gw_sc.get("finding_count") == 0,
    f"by_id={by_id}",
)

# =========================================================================
# 2~11. OmpSandbox + sb.root 임시 DB + Streamable HTTP MCP 서버 검증
# =========================================================================
HTTP_TOKEN = "omp24-demo-bearer-token-9876"

with OmpSandbox("omp-24") as sb, http_auth_mcp.RunbookHttpMcpServer(expected_token=HTTP_TOKEN) as http_srv:
    # 2. 임시 샌드박스(sb.root)에 SQLite DB 생성 (저장소에 .db 파일 절대 생성 금지!) + ?mode=ro 쓰기 잠금 검증
    db_file = sb.root / "tickets.db"
    seeded = seed_db.seed_database(db_file)
    ro_delete_blocked = False
    ro_ddl_blocked = False
    try:
        conn = tickets_mcp.open_readonly(db_file)
        try:
            conn.execute("DELETE FROM tickets")
        finally:
            conn.close()
    except sqlite3.OperationalError:
        ro_delete_blocked = True
    try:
        conn = tickets_mcp.open_readonly(db_file)
        try:
            conn.execute("CREATE TABLE hacked(id INT)")
        finally:
            conn.close()
    except sqlite3.OperationalError:
        ro_ddl_blocked = True
    check(
        "2) 읽기 전용 SQLite(?mode=ro + query_only): sb.root DB 6건 시딩(저장소 무오염) & DELETE/CREATE 모두 OperationalError 차단",
        seeded == 6
        and db_file.is_file()
        and not (HERE / "tickets.db").exists()
        and ro_delete_blocked
        and ro_ddl_blocked,
        f"seeded={seeded} repo_db={(HERE / 'tickets.db').exists()} ro={(ro_delete_blocked, ro_ddl_blocked)}",
    )

    base_mcp_cfg = "mcp:\n  shared: false\n  startupTimeoutMs: 5000\ntools:\n  commands: false\n"
    sb.write_config(base_mcp_cfg)

    # 3. 프로젝트 .omp/mcp.json의 이중 stdio 서버(tickets + lintcli) 실제 OMP 연동 및 교차 조회
    proc_dual, _, llm_dual = sb.run_scripted(
        [
            ("tool", "mcp__tickets_search_tickets", {"status": "open", "limit": 5}),
            ("tool", "mcp__lintcli_scan_file", {"file": "services/payment.py"}),
            ("tool", "mcp__tickets_ticket_stats", {"group_by": "severity"}),
            "DUAL-STDIO-DONE",
        ],
        "열린 장애 티켓을 조회하고 payment.py 결함과 심각도 통계를 확인해줘",
        HERE,
        extra_env={"TICKETS_DB": str(db_file)},
    )
    dual_tools = llm_dual.tool_names(llm_dual.main_requests()[0]) if llm_dual.main_requests() else []
    dual_res = "\n".join(llm_dual.tool_results())
    check(
        "3) 프로젝트 .omp/mcp.json 이중 stdio 연동: tickets(3개) + lintcli(2개) 도구 모두 로드되고 교차 조회 성공",
        proc_dual.returncode == 0
        and {"mcp__tickets_search_tickets", "mcp__tickets_get_ticket", "mcp__tickets_ticket_stats"} <= set(dual_tools)
        and {"mcp__lintcli_list_files", "mcp__lintcli_scan_file"} <= set(dual_tools)
        and "1001" in dual_res
        and "NO-TIMEOUT" in dual_res
        and "BARE-EXCEPT" in dual_res
        and '"SEV1": 1' in dual_res,
        f"rc={proc_dual.returncode} mcp_tools={[t for t in dual_tools if 'mcp__' in t]} res={dual_res[:400]}",
    )

    # 4. Streamable HTTP MCP 서버(type: http + Bearer 헤더) + 이중 stdio 통합 워크스페이스(sb.root)
    multi_proj = sb.root / "multi_proj"
    (multi_proj / ".omp").mkdir(parents=True)
    full_mcp_config = {
        "mcpServers": {
            "tickets": {
                "type": "stdio",
                "command": sys.executable,
                "args": [str(HERE / "tickets_mcp.py")],
            },
            "lintcli": {
                "type": "stdio",
                "command": sys.executable,
                "args": [str(HERE / "lint_cli_mcp.py")],
            },
            "runbooks": {
                "type": "http",
                "url": http_srv.url,
                "headers": {"Authorization": f"Bearer {HTTP_TOKEN}"},
            },
        }
    }
    (multi_proj / ".omp/mcp.json").write_text(json.dumps(full_mcp_config, indent=2), encoding="utf-8")

    proc_http, _, llm_http = sb.run_scripted(
        [
            ("tool", "mcp__runbooks_service_health", {"service": "payment"}),
            ("tool", "mcp__runbooks_lookup_runbook", {"id": "payment-timeout"}),
            "HTTP-MCP-DONE",
        ],
        "HTTP runbooks MCP로 payment 헬스와 런북을 조회해줘",
        multi_proj,
        extra_env={"TICKETS_DB": str(db_file)},
    )
    http_tools = llm_http.tool_names(llm_http.main_requests()[0]) if llm_http.main_requests() else []
    http_res = "\n".join(llm_http.tool_results())
    check(
        "4) Streamable HTTP MCP(Bearer 인증): Authorization 헤더 전송, runbooks 도구 2개 탐지 및 정상 호출",
        proc_http.returncode == 0
        and {"mcp__runbooks_service_health", "mcp__runbooks_lookup_runbook"} <= set(http_tools)
        and "bearer-verified" in http_res
        and "payments-oncall" in http_res
        and f"Bearer {HTTP_TOKEN}" in http_srv.seen_auth_headers,
        f"rc={proc_http.returncode} tools={[t for t in http_tools if 'runbooks' in t]} res={http_res[:300]}",
    )

    # 5. HTTP MCP 잘못된 Bearer 토큰(401 거부) 시에도 형제 stdio 서버는 영향 없이 정상 동작
    bad_auth_proj = sb.root / "bad_auth_proj"
    (bad_auth_proj / ".omp").mkdir(parents=True)
    (bad_auth_proj / ".omp/mcp.json").write_text(
        json.dumps(
            {
                "mcpServers": {
                    "runbooks": {
                        "type": "http",
                        "url": http_srv.url,
                        "headers": {"Authorization": "Bearer WRONG-TOKEN"},
                    },
                    "tickets": {
                        "type": "stdio",
                        "command": sys.executable,
                        "args": [str(HERE / "tickets_mcp.py")],
                    },
                }
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    rej_before = http_srv.rejected_count
    proc_401, _, llm_401 = sb.run_scripted(
        [("tool", "mcp__tickets_get_ticket", {"id": 1001}), "AUTH-401-ISOLATED"],
        "티켓 1001 조회",
        bad_auth_proj,
        extra_env={"TICKETS_DB": str(db_file)},
    )
    tools_401 = llm_401.tool_names(llm_401.main_requests()[0]) if llm_401.main_requests() else []
    check(
        "5) HTTP Bearer 401 인증 실패 격리: 잘못된 토큰으로 runbooks는 거부(401)되지만 형제 tickets 서버는 정상 실행",
        proc_401.returncode == 0
        and http_srv.rejected_count > rej_before
        and not any("runbooks" in t for t in tools_401)
        and "mcp__tickets_get_ticket" in tools_401
        and any("1001" in r for r in llm_401.tool_results()),
        f"rej={http_srv.rejected_count - rej_before} tools={[t for t in tools_401 if 'mcp__' in t]}",
    )

    # 6. 거버넌스 1: --only-mcp tickets — tickets 서버만 남기고 lintcli·runbooks 제외
    proc_only, _, llm_only = sb.run_scripted(
        ["ONLY-TICKETS-OK"],
        "hi",
        multi_proj,
        extra_args=["--only-mcp", "tickets"],
        extra_env={"TICKETS_DB": str(db_file)},
    )
    tools_only = llm_only.tool_names(llm_only.main_requests()[0]) if llm_only.main_requests() else []
    check(
        "6) 거버넌스 --only-mcp tickets: tickets 도구만 노출되고 lintcli·runbooks는 제외됨",
        proc_only.returncode == 0
        and any(t.startswith("mcp__tickets_") for t in tools_only)
        and not any(t.startswith(("mcp__lintcli_", "mcp__runbooks_")) for t in tools_only),
        str([t for t in tools_only if "mcp__" in t]),
    )

    # 7. 거버넌스 2: mcp.allowedServers: [runbooks]
    sb.write_config(
        "mcp:\n  shared: false\n  startupTimeoutMs: 5000\n  allowedServers:\n    - runbooks\ntools:\n  commands: false\n"
    )
    proc_allow, _, llm_allow = sb.run_scripted(
        ["ALLOWED-OK"],
        "hi",
        multi_proj,
        extra_env={"TICKETS_DB": str(db_file)},
    )
    tools_allow = llm_allow.tool_names(llm_allow.main_requests()[0]) if llm_allow.main_requests() else []
    check(
        "7) 거버넌스 mcp.allowedServers=[runbooks]: 허용 목록의 runbooks만 노출되고 tickets·lintcli 차단",
        proc_allow.returncode == 0
        and any(t.startswith("mcp__runbooks_") for t in tools_allow)
        and not any(t.startswith(("mcp__tickets_", "mcp__lintcli_")) for t in tools_allow),
        str([t for t in tools_allow if "mcp__" in t]),
    )

    # 8. 거버넌스 3: mcp.enableProjectConfig: false — 프로젝트 .omp/mcp.json 완전 무시
    sb.write_config(
        "mcp:\n  shared: false\n  startupTimeoutMs: 5000\n  enableProjectConfig: false\ntools:\n  commands: false\n"
    )
    proc_noproj, _, llm_noproj = sb.run_scripted(
        ["NO-PROJ-MCP-OK"],
        "hi",
        multi_proj,
        extra_env={"TICKETS_DB": str(db_file)},
    )
    tools_noproj = llm_noproj.tool_names(llm_noproj.main_requests()[0]) if llm_noproj.main_requests() else []
    check(
        "8) 거버넌스 mcp.enableProjectConfig=false: 프로젝트 .omp/mcp.json의 3개 서버가 모두 로드되지 않음",
        proc_noproj.returncode == 0 and not any(t.startswith("mcp__") for t in tools_noproj),
        str([t for t in tools_noproj if "mcp__" in t]),
    )

    # 9~10. 장애 격리 + isError:true 복구 (고장난 stdout-corrupt & crash 서버 2종이 정상 3종과 공존!)
    sb.write_config(base_mcp_cfg)
    pitfall_proj = sb.root / "pitfall_proj"
    (pitfall_proj / ".omp").mkdir(parents=True)
    pitfall_cfg = {
        "mcpServers": {
            "broken_stdout": {
                "type": "stdio",
                "command": sys.executable,
                "args": [str(HERE / "broken_mcp.py"), "--mode", "stdout-corrupt"],
                "timeout": 1500,
            },
            "broken_crash": {
                "type": "stdio",
                "command": sys.executable,
                "args": [str(HERE / "broken_mcp.py"), "--mode", "crash"],
            },
            **full_mcp_config["mcpServers"],
        }
    }
    (pitfall_proj / ".omp/mcp.json").write_text(json.dumps(pitfall_cfg, indent=2), encoding="utf-8")

    proc_pit, _, llm_pit = sb.run_scripted(
        [
            # 잘못된 티켓 ID -> isError:true 복구 힌트 수신 후 다음 턴에 #1001로 복구
            ("tool", "mcp__tickets_get_ticket", {"id": 9999}),
            ("tool", "mcp__tickets_get_ticket", {"id": 1001}),
            # 경로 탈출 시도 -> isError:true 거부 수신 후 다음 턴에 정상 경로로 복구
            ("tool", "mcp__lintcli_scan_file", {"file": "../check.py"}),
            ("tool", "mcp__lintcli_scan_file", {"file": "services/billing.py"}),
            # 없는 런북 -> isError:true 수신 후 정상 런북으로 복구
            ("tool", "mcp__runbooks_lookup_runbook", {"id": "unknown-rb"}),
            ("tool", "mcp__runbooks_lookup_runbook", {"id": "billing-fullscan"}),
            "PITFALL-RECOVERY-DONE",
        ],
        "고장난 서버가 섞인 환경에서 장애 격리와 isError 복구를 검증해줘",
        pitfall_proj,
        extra_env={"TICKETS_DB": str(db_file)},
    )
    pit_tools = llm_pit.tool_names(llm_pit.main_requests()[0]) if llm_pit.main_requests() else []
    pit_res = llm_pit.tool_results()
    check(
        "9) 장애 격리(Fault Isolation): stdout-corrupt·crash 서버 2종이 공존해도 세션이 유지되고 정상 3서버 모두 로드",
        proc_pit.returncode == 0
        and not any("broken_" in t for t in pit_tools)
        and {"mcp__tickets_get_ticket", "mcp__lintcli_scan_file", "mcp__runbooks_lookup_runbook"} <= set(pit_tools),
        f"rc={proc_pit.returncode} tools={[t for t in pit_tools if 'mcp__' in t]}",
    )
    check(
        "10) isError:true 세션 무중단 복구: 없는 티켓(#9999)·경로 탈출(../check.py)·없는 런북 오류 후 즉시 정상 재호출 성공",
        len(pit_res) >= 6
        and "티켓 #9999" in pit_res[0] and "1001" in pit_res[1]
        and "경로 탈출" in pit_res[2] and "SELECT-STAR" in pit_res[3]
        and "unknown-rb" in pit_res[4] and "billing-oncall" in pit_res[5],
        f"pit_res={pit_res}",
    )

    # 11. OMP 고유 동작 검증: tools.commands=true(기본값)에서는 MCP 도구가 bash 명령 카탈로그로 마운트되고 OpenAI tools 배열은 경량 유지
    sb.write_config("mcp:\n  shared: false\n  startupTimeoutMs: 5000\ntools:\n  commands: true\n")
    proc_cmd, _, llm_cmd = sb.run_scripted(
        [("tool", "mcp__runbooks_service_health", {"service": "gateway"}), "CMD-MODE-OK"],
        "gateway 상태 확인",
        multi_proj,
        extra_env={"TICKETS_DB": str(db_file)},
    )
    cmd_reqs = llm_cmd.main_requests()
    cmd_tools = llm_cmd.tool_names(cmd_reqs[0]) if cmd_reqs else []
    cmd_sys = "\n".join(llm_cmd.message_text(m) for m in cmd_reqs[0]["messages"] if m["role"] in ("system", "developer")) if cmd_reqs else ""
    check(
        "11) OMP tools.commands=true(기본값): OpenAI tools 배열에는 mcp__* 스키마를 싣지 않고 시스템 프롬프트 명령 카탈로그로 경량 마운트",
        proc_cmd.returncode == 0
        and not any(t.startswith("mcp__") for t in cmd_tools)
        and "mcp__runbooks_service_health" in cmd_sys
        and any('"healthy"' in r for r in llm_cmd.tool_results()),
        f"tools={[t for t in cmd_tools if 'mcp__' in t]} in_sys={'mcp__runbooks_service_health' in cmd_sys} res={llm_cmd.tool_results()}",
    )

finish()
