"""V2-23 검증: 읽기 전용 SQLite MCP(tickets) + CLI 래퍼 MCP(lintcli)의 보안 방어 및 단일 execute Code Mode 교차 상관 분석 확인."""
import json
import pathlib
import sqlite3
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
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


# 1. Static source defense check: lint_cli_mcp.py never uses shell=True
lint_src = (HERE / "lint_cli_mcp.py").read_text(encoding="utf-8")
check("lint_cli_mcp.py 소스에 shell=True가 전혀 없음", "shell=True" not in lint_src)

# 2. Direct MCP JSON-RPC security checks for lint_cli_mcp.py
lint_resps = rpc_call(
    HERE / "lint_cli_mcp.py",
    [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "scan_file", "arguments": {"file": "--list-rules"}}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "scan_file", "arguments": {"file": "../../etc/passwd"}}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "scan_file", "arguments": {"file": "/etc/passwd"}}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "scan_file", "arguments": {"file": "services/payment.py; echo PWNED"}}},
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "scan_file", "arguments": {"file": "services/payment.py"}}},
        {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "scan_file", "arguments": {"file": "services/gateway.py"}}},
    ],
)
by_id = {r["id"]: r["result"] for r in lint_resps if "result" in r}
check(
    "CLI 래퍼 방어 1: 옵션 주입(--list-rules)을 isError:true로 거부",
    by_id.get(1, {}).get("isError") is True and "옵션 주입" in by_id[1]["content"][0]["text"],
    str(by_id.get(1)),
)
check(
    "CLI 래퍼 방어 2: 경로 탈출(../../etc/passwd)과 절대 경로(/etc/passwd)를 isError:true로 거부",
    by_id.get(2, {}).get("isError") is True and by_id.get(3, {}).get("isError") is True,
    f"id2={by_id.get(2)} id3={by_id.get(3)}",
)
check(
    "CLI 래퍼 방어 3: 셸 메타문자 주입(services/payment.py; echo PWNED)을 isError:true로 차단",
    by_id.get(4, {}).get("isError") is True and "허용되지 않는 문자" in by_id[4]["content"][0]["text"],
    str(by_id.get(4)),
)
pay_lint = json.loads(by_id[5]["content"][0]["text"]) if 5 in by_id and not by_id[5].get("isError") else {}
gw_lint = json.loads(by_id[6]["content"][0]["text"]) if 6 in by_id and not by_id[6].get("isError") else {}
check(
    "CLI 래퍼 정상 동작: payment.py에서 NO-TIMEOUT·BARE-EXCEPT 2건 탐지, gateway.py는 0건",
    pay_lint.get("finding_count") == 2
    and {f["rule"] for f in pay_lint.get("findings", [])} == {"NO-TIMEOUT", "BARE-EXCEPT"}
    and gw_lint.get("finding_count") == 0,
    f"pay={pay_lint} gw={gw_lint}",
)

# 3. Isolated sandbox: seed SQLite DB in sb.root (zero stray files in repo!)
with OpenCodeV2Sandbox("v2-23") as sb:
    db_file = sb.root / "tickets.db"
    seeded = seed_db.seed_database(db_file)
    check("임시 샌드박스에 결정적 장애 티켓 DB(6건) 생성 성공", seeded == 6 and db_file.is_file())

    # Verify read-only SQLite lock rejects DELETE / DROP
    ro_blocked = False
    try:
        conn = tickets_mcp.open_readonly(db_file)
        try:
            conn.execute("DELETE FROM tickets")
        finally:
            conn.close()
    except sqlite3.OperationalError:
        ro_blocked = True
    check("tickets_mcp.open_readonly()는 DELETE/쓰기 시도를 OperationalError로 차단", ro_blocked)

    # 4. Real opencode v2.6.7 Code Mode test: BOTH servers connected + SINGLE execute chains them!
    correlate_js = """
const rawOpen = await tools.tickets.search_tickets({ status: "open", limit: 10 });
const rawStats = await tools.tickets.ticket_stats({ group_by: "severity" });
const parseTool = (res) => {
  if (typeof res === "string") return JSON.parse(res);
  if (res && Array.isArray(res.content) && res.content[0]?.text) return JSON.parse(res.content[0].text);
  return res;
};
const openData = parseTool(rawOpen);
const statsData = parseTool(rawStats);
const correlated = await Promise.all(
  openData.tickets.map(async (t) => {
    const lintRaw = await tools.lintcli.scan_file({ file: t.file_hint });
    const lint = parseTool(lintRaw);
    return {
      ticket_id: t.id,
      service: t.service,
      severity: t.severity,
      file: t.file_hint,
      lint_count: lint.finding_count,
      rules: lint.findings.map((f) => f.rule),
    };
  })
);
return { total_open: openData.total, severity_counts: statsData.counts, correlated };
""".strip()

    bad_service_js = 'return await tools.tickets.search_tickets({ service: "unknown_svc" });'
    missing_ticket_js = 'return await tools.tickets.get_ticket({ id: 9999 });'

    proc, events, llm = sb.run_scripted(
        [
            ("tool", "execute", {"code": correlate_js}),
            ("tool", "execute", {"code": bad_service_js}),
            ("tool", "execute", {"code": missing_ticket_js}),
            "CORRELATION-DONE",
        ],
        "열린 장애 티켓과 해당 서비스 소스 파일의 정적 분석 결함을 한 번에 상관 분석해줘.",
        HERE,
        extra_env={"TICKETS_DB": str(db_file)},
    )
    check("opencode v2 run 정상 종료", proc.returncode == 0, proc.stderr[-400:])

    reqs = llm.main_requests()
    model_tools = llm.tool_names(reqs[0]) if reqs else []
    check(
        "Code Mode 확인: 모델 도구 목록에 execute만 노출되고 tickets_*·lintcli_* 개별 스키마 6개는 쏟아지지 않음",
        "execute" in model_tools
        and not any(t.startswith(("tickets_", "lintcli_")) for t in model_tools),
        str(model_tools),
    )

    results = llm.tool_results()
    # Parse correlated JSON output from first execute result
    corr_obj = None
    for r in results:
        if '"total_open"' in r and '"correlated"' in r:
            try:
                corr_obj = json.loads(r)
            except json.JSONDecodeError:
                pass
            break

    corr_by_id = {c["ticket_id"]: c for c in (corr_obj or {}).get("correlated", [])}
    check(
        "단일 execute 호출로 tickets(SQLite) + lintcli(CLI 래퍼) 교차 상관 분석 완료 (#1001→NO-TIMEOUT/BARE-EXCEPT, #1002→SELECT-STAR/TODO-FIXME)",
        corr_obj is not None
        and corr_obj.get("total_open") == 2
        and set(corr_by_id.get(1001, {}).get("rules", [])) == {"NO-TIMEOUT", "BARE-EXCEPT"}
        and set(corr_by_id.get(1002, {}).get("rules", [])) == {"SELECT-STAR", "TODO-FIXME"}
        and corr_obj.get("severity_counts", {}).get("SEV1") == 1,
        str(results[:2])[:600],
    )
    check(
        "Code Mode 사전 스키마 검증(enum 오류)과 서버 측 isError 안내(#9999 없음)가 모두 복구 힌트를 제공함",
        any('Expected "payment" | "auth" | "gateway" | "billing"' in r for r in results)
        and any("티켓 #9999을 찾지 못했습니다" in r and "search_tickets" in r for r in results),
        str(results)[:700],
    )

finish()
