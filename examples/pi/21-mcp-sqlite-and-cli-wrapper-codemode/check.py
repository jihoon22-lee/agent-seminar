"""PI-21 검증: 읽기 전용 SQLite MCP(tickets) + 보안 CLI 래퍼 MCP(lintcli) + Pi QuickJS codemode Promise.all 교차 조인."""
from __future__ import annotations

import json
import pathlib
import sqlite3
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, _parse_json, check, finish  # noqa: E402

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


# 1. 정적 보안 검증: lint_cli_mcp.py에 shell=True가 전혀 없음
lint_src = (HERE / "lint_cli_mcp.py").read_text(encoding="utf-8")
check("lint_cli_mcp.py 소스에 shell=True가 전혀 없음", "shell=True" not in lint_src)

# 2~5. lint_cli_mcp.py 직접 JSON-RPC 보안 방어 검증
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
    "CLI 래퍼 방어 2: 경로 탈출(../../etc/passwd) 및 절대 경로(/etc/passwd)를 isError:true로 거부",
    by_id.get(2, {}).get("isError") is True and by_id.get(3, {}).get("isError") is True,
    f"id2={by_id.get(2)} id3={by_id.get(3)}",
)
check(
    "CLI 래퍼 방어 3: 셸 메타문자 주입(services/payment.py; echo PWNED)을 isError:true로 차단",
    by_id.get(4, {}).get("isError") is True and "허용되지 않는 문자" in by_id[4]["content"][0]["text"],
    str(by_id.get(4)),
)
pay_lint = by_id.get(5, {}).get("structuredContent") or {}
gw_lint = by_id.get(6, {}).get("structuredContent") or {}
check(
    "CLI 래퍼 정상 동작: payment.py에서 NO-TIMEOUT·BARE-EXCEPT 2건 탐지, gateway.py는 0건",
    pay_lint.get("finding_count") == 2
    and {f["rule"] for f in pay_lint.get("findings", [])} == {"NO-TIMEOUT", "BARE-EXCEPT"}
    and gw_lint.get("finding_count") == 0,
    f"pay={pay_lint} gw={gw_lint}",
)

# 6~12. 격리 샌드박스: sb.root에 임시 SQLite DB 생성 (레포에 .db 절대 생성 안 함!)
with PiSandbox("pi-21") as sb:
    db_file = sb.root / "tickets.db"
    seeded = seed_db.seed_database(db_file)
    check(
        "임시 샌드박스(sb.root)에 결정적 장애 티켓 DB(6건) 생성 및 레포 오염 없음",
        seeded == 6 and db_file.is_file() and not (HERE / "tickets.db").exists(),
        f"seeded={seeded} repo_db_exists={(HERE / 'tickets.db').exists()}",
    )

    # 읽기 전용 잠금(?mode=ro + PRAGMA query_only=ON) 검증: DELETE/CREATE 모두 차단
    ro_delete_blocked = False
    ro_create_blocked = False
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
        ro_create_blocked = True
    check(
        "tickets_mcp.open_readonly()는 DELETE·DDL 쓰기 시도를 sqlite3.OperationalError로 차단",
        ro_delete_blocked and ro_create_blocked,
        f"delete_blocked={ro_delete_blocked} create_blocked={ro_create_blocked}",
    )

    # 샌드박스 trust.json에 HERE 등록 후 pi mcp list --json으로 두 서버 모두 정상 연결 확인
    (sb.agent_dir / "trust.json").write_text(
        json.dumps({str(HERE.resolve()): True}, indent=2),
        encoding="utf-8",
    )
    list_proc = sb.pi(["mcp", "list", "--json"], HERE, extra_env={"TICKETS_DB": str(db_file)})
    list_json = _parse_json(list_proc.stdout, list_proc.stderr)
    srv_map = {s["name"]: s for s in list_json.get("servers", [])}
    check(
        "pi mcp list --json으로 tickets(3개 도구) + lintcli(3개 도구) 양쪽 stdio 서버 모두 connected 확인",
        list_proc.returncode == 0
        and srv_map.get("tickets", {}).get("state") == "connected"
        and srv_map.get("lintcli", {}).get("state") == "connected"
        and len(srv_map.get("tickets", {}).get("tools", [])) == 3
        and len(srv_map.get("lintcli", {}).get("tools", [])) == 3,
        f"rc={list_proc.returncode} srvs={srv_map}",
    )

    # 단일 QuickJS codemode 스크립트로 두 MCP 서버(tickets + lintcli)를 Promise.all 병렬 교차 조인!
    correlate_js = """
const unpack = (res) => res.structuredContent ?? JSON.parse(res.content[0].text);

const [openRaw, statsRaw, filesRaw] = await Promise.all([
  tools.mcp__tickets__search_tickets({ status: "open", limit: 10 }),
  tools.mcp__tickets__ticket_stats({ group_by: "severity" }),
  tools.mcp__lintcli__list_files({}),
]);

const openData = unpack(openRaw);
const statsData = unpack(statsRaw);
const filesData = unpack(filesRaw);

const correlated = await Promise.all(
  openData.tickets.map(async (t) => {
    const lintRaw = await tools.mcp__lintcli__scan_file({ file: t.file_hint });
    const lint = unpack(lintRaw);
    return {
      ticket_id: t.id,
      service: t.service,
      severity: t.severity,
      file: t.file_hint,
      lint_count: lint.finding_count,
      rules: lint.findings.map((f) => f.rule),
    };
  }),
);

return {
  total_open: openData.total,
  repo_file_count: filesData.files.length,
  severity_counts: statsData.counts,
  correlated,
};
""".strip()

    # 2차 codemode 스크립트: codemode 내부에서 보안 거부(isError:true) 및 스키마 오류(reject) 복구 확인
    guard_js = """
const [traversalRes, missingTicketRes] = await Promise.all([
  tools.mcp__lintcli__scan_file({ file: "../check.py" }),
  tools.mcp__tickets__get_ticket({ id: 9999 }),
]);

let schemaRejected = null;
try {
  await tools.mcp__tickets__search_tickets({ service: "unknown_svc" });
} catch (err) {
  schemaRejected = String(err.message || err);
}

return {
  traversal_is_error: traversalRes.isError === true,
  traversal_msg: traversalRes.content[0].text,
  missing_is_error: missingTicketRes.isError === true,
  missing_msg: missingTicketRes.content[0].text,
  schema_rejected: schemaRejected,
};
""".strip()

    proc, events, llm = sb.run_scripted(
        [
            ("tool", "codemode", {"code": correlate_js}),
            ("tool", "codemode", {"code": guard_js}),
            "PI21-CORRELATION-DONE",
        ],
        "열린 장애 티켓과 해당 서비스 소스 파일의 정적 분석 결함을 단일 codemode 스크립트로 교차 조인해줘.",
        HERE,
        approve=True,
        extra_env={"TICKETS_DB": str(db_file)},
    )
    check("pi codemode 다중 서버 교차 조인 세션 정상 종료", proc.returncode == 0, proc.stderr[-500:])

    reqs = llm.main_requests()
    model_tools = llm.tool_names(reqs[0]) if reqs else []
    check(
        "exposure:codemode 확인 — LLM tools 배열에 codemode만 노출되고 개별 mcp__tickets__*/mcp__lintcli__* 6개는 숨겨짐",
        "codemode" in model_tools
        and not any(t.startswith(("mcp__tickets__", "mcp__lintcli__")) for t in model_tools),
        str(model_tools),
    )

    results = llm.tool_results()
    corr_obj = None
    guard_obj = None
    for r in results:
        for line in r.splitlines():
            line_s = line.strip()
            if line_s.startswith("{"):
                try:
                    parsed = json.loads(line_s)
                except json.JSONDecodeError:
                    continue
                if "correlated" in parsed and "total_open" in parsed:
                    corr_obj = parsed
                elif "traversal_is_error" in parsed:
                    guard_obj = parsed

    corr_by_id = {c["ticket_id"]: c for c in (corr_obj or {}).get("correlated", [])}
    check(
        "단일 codemode Promise.all 교차 조인 성공 (#1001→NO-TIMEOUT/BARE-EXCEPT, #1002→SELECT-STAR/TODO-FIXME, SEV1=1)",
        corr_obj is not None
        and corr_obj.get("total_open") == 2
        and corr_obj.get("repo_file_count") == 3
        and set(corr_by_id.get(1001, {}).get("rules", [])) == {"NO-TIMEOUT", "BARE-EXCEPT"}
        and set(corr_by_id.get(1002, {}).get("rules", [])) == {"SELECT-STAR", "TODO-FIXME"}
        and corr_obj.get("severity_counts", {}).get("SEV1") == 1,
        f"corr_obj={corr_obj} raw={results[:1]}",
    )

    check(
        "codemode 내부 보안·오류 경계: 경로 탈출(isError) + 없는 티켓 #9999(isError 힌트) + enum 스키마 위반(catch) 모두 안전 처리",
        guard_obj is not None
        and guard_obj.get("traversal_is_error") is True
        and "밖의 경로" in str(guard_obj.get("traversal_msg", ""))
        and guard_obj.get("missing_is_error") is True
        and "티켓 #9999" in str(guard_obj.get("missing_msg", ""))
        and bool(guard_obj.get("schema_rejected")),
        f"guard_obj={guard_obj} raw={results[-1:] if results else ''}",
    )

finish()
