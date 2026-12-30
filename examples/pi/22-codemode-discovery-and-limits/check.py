"""PI-22 검증: QuickJS Codemode 심층 메커니즘 — 런타임 탐색(api/searchTools/describe*/ALL_TOOLS/tool_search), store/load 다중 턴 상태 및 실패 롤백, 예외·미존재 도구 복구, direct vs codemode 스키마 페이로드 정량 비교."""
from __future__ import annotations

import json
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
SERVER = HERE / "enterprise_mcp.py"

with PiSandbox("pi-22") as sb:
    work_dir = sb.root / "work"
    work_dir.mkdir()

    # =========================================================================
    # Part A: exposure="direct" (16개 MCP 도구 스키마 전체를 LLM tools 배열에 직접 선언)
    # =========================================================================
    sb.write_global_mcp({
        "mcpServers": {
            "enterprise": {
                "command": sys.executable,
                "args": [str(SERVER)],
                "exposure": "direct",
                "description": "16-tool enterprise operations suite",
            }
        }
    })
    proc_direct, _, llm_direct = sb.run_scripted(
        ["DIRECT-OK"],
        "인보이스 도구 확인",
        work_dir,
        approve=True,
    )
    reqs_direct = llm_direct.main_requests()
    direct_tools_raw = reqs_direct[0]["tools"] if reqs_direct else []
    direct_tool_names = llm_direct.tool_names(reqs_direct[0]) if reqs_direct else []
    direct_bytes = len(json.dumps(direct_tools_raw, ensure_ascii=False).encode("utf-8"))
    direct_mcp_count = sum(1 for n in direct_tool_names if n.startswith("mcp__enterprise__"))

    check(
        "대조군(direct 모드): 16개 MCP 도구 스키마 전체가 LLM 요청 tools 배열에 선언됨",
        proc_direct.returncode == 0 and direct_mcp_count == 16,
        f"rc={proc_direct.returncode} mcp_cnt={direct_mcp_count} bytes={direct_bytes}",
    )

    # =========================================================================
    # Part B: exposure="codemode" + deploy_* 만 "deferred" 혼합 구성
    # =========================================================================
    sb.write_global_mcp({
        "mcpServers": {
            "enterprise": {
                "command": sys.executable,
                "args": [str(SERVER)],
                "exposure": "codemode",
                "toolExposure": {
                    "deploy_*": "deferred",
                },
                "description": "16-tool enterprise operations suite",
            }
        }
    })

    # Turn 1: 런타임 도구 탐색(api, searchTools, describeTool, describeNamespace) + store() 저장
    # 주의: codemode/deferred 서버는 백그라운드 연결되므로 첫 턴 api("enterprise")가 pending namespace 완료를 대기한다.
    script_discover = """
const nsApi = await api("enterprise");
const searchApi = await api({ query: "refund invoice", namespace: "enterprise", limit: 4 });
const bm25 = await searchTools("invoice refund", { namespace: "enterprise", limit: 5 });
const descTool = await describeTool("mcp__enterprise__billing_list_invoices");
const descNs = await describeNamespace("mcp__enterprise");

const invRes = await tools.mcp__enterprise__billing_list_invoices({ status: "overdue" });
const invData = invRes.structuredContent ?? JSON.parse(invRes.content[0].text);
const topOverdue = invData.invoices
  .slice()
  .sort((a, b) => b.amount_usd - a.amount_usd)
  .map((x) => ({ id: x.id, amount_usd: x.amount_usd, days_overdue: x.days_overdue }));

store("overdue_summary", { count: topOverdue.length, top_id: topOverdue[0].id, items: topOverdue });
store("temp_cursor", "cursor-turn-1");
console.log("discovered enterprise tools:", descNs?.tools?.length ?? 0);

return {
  has_api_text: typeof nsApi === "string" && nsApi.includes("billing_list_invoices"),
  has_search_api: typeof searchApi === "string" && searchApi.includes("billing_simulate_refund"),
  bm25_top: bm25.map((x) => x.name),
  desc_tool_ok: typeof descTool === "string" && descTool.includes("billing_list_invoices"),
  desc_ns_count: descNs?.tools?.length ?? 0,
  desc_ns_has_instructions: Boolean(descNs?.instructions && descNs.instructions.includes("16 tools")),
  saved_top_id: topOverdue[0].id,
};
""".strip()

    # Turn 2: 의도적 런타임 예외 발생 + 실패 스크립트의 store() 롤백 및 부분 출력 보존 확인
    script_throw = """
text("PARTIAL-OUTPUT-BEFORE-CRASH");
store("rolled_back_key", "MUST_NOT_PERSIST");
throw new Error("SIMULATED_QUICKJS_RUNTIME_BOOM");
""".strip()

    # Turn 3: 존재하지 않는 도구 호출 → Script failed 반환 후에도 세션 유지 확인
    script_missing = """
await tools.mcp__enterprise__does_not_exist_tool({ foo: 1 });
return { unreachable: true };
""".strip()

    # Turn 4: 2회 연속 실패 이후에도 세션 정상 지속!
    #   - 연결 완료 후 워커에서는 ALL_TOOLS 스냅샷에도 16개 enterprise 도구가 모두 반영됨
    #   - Turn 1 store() 유지, Turn 2 실패 스크립트 store() 롤백, store(key, undefined) 삭제 검증
    script_recover = """
const saved = load("overdue_summary");
const rolledBack = load("rolled_back_key");
const tempBefore = load("temp_cursor");
store("temp_cursor", undefined);

const enterpriseInAllTools = ALL_TOOLS.filter((t) => t.name.startsWith("mcp__enterprise__")).length;
const detailRes = await tools.mcp__enterprise__billing_get_invoice({ invoice_id: saved.top_id });
const detailData = detailRes.structuredContent ?? JSON.parse(detailRes.content[0].text);

return {
  survived_after_errors: true,
  all_tools_enterprise_count: enterpriseInAllTools,
  loaded_count: saved?.count,
  loaded_top_id: saved?.top_id,
  rolled_back_is_undefined: rolledBack === undefined,
  temp_before: tempBefore,
  invoice_customer: detailData.invoice.customer,
  invoice_amount: detailData.invoice.amount_usd,
};
""".strip()

    # Turn 5: store(key, undefined) 삭제 영속성 + // @options 헤더(max_output_tokens) 동작 확인
    script_verify_del = """// @options: {"max_output_tokens": 500, "timeout_ms": 15000}
return {
  temp_after_delete_is_undefined: load("temp_cursor") === undefined,
  summary_still_present: load("overdue_summary")?.top_id ?? null,
};""".strip()

    # Turn 6: 잘못된 위치의 // @options 지시어는 실행 전 거부됨 (codemode 규약)
    script_bad_opt = """
const x = 1;
// @options: {"max_output_tokens": 500}
return x;
""".strip()

    proc_cm, _, llm_cm = sb.run_scripted(
        [
            ("tool", "codemode", {"code": script_discover}),
            ("tool", "codemode", {"code": script_throw}),
            ("tool", "codemode", {"code": script_missing}),
            ("tool", "codemode", {"code": script_recover}),
            ("tool", "codemode", {"code": script_verify_del}),
            ("tool", "codemode", {"code": script_bad_opt}),
            ("tool", "tool_search", {"query": "deploy canary health"}),
            "CODEMODE-DEEP-DONE",
        ],
        "enterprise 도구 탐색, 연체 인보이스 분석, 오류 복구 및 deferred 도구 로딩을 수행해줘.",
        work_dir,
        approve=True,
    )

    check("codemode 심층 다중 턴(오류 3회 포함 + tool_search) 세션 정상 종료", proc_cm.returncode == 0, proc_cm.stderr[-500:])

    reqs_cm = llm_cm.main_requests()
    cm_tools_raw_t0 = reqs_cm[0]["tools"] if reqs_cm else []
    cm_tool_names_t0 = llm_cm.tool_names(reqs_cm[0]) if reqs_cm else []
    cm_bytes = len(json.dumps(cm_tools_raw_t0, ensure_ascii=False).encode("utf-8"))
    cm_mcp_count_t0 = sum(1 for n in cm_tool_names_t0 if n.startswith("mcp__enterprise__"))
    savings_pct = ((direct_bytes - cm_bytes) / direct_bytes * 100.0) if direct_bytes else 0.0

    print(
        f"[INFO] LLM tools payload comparison (16 MCP tools): "
        f"direct={direct_bytes:,}B ({len(direct_tool_names)} tools, {direct_mcp_count} MCP) vs "
        f"codemode={cm_bytes:,}B ({len(cm_tool_names_t0)} tools, {cm_mcp_count_t0} MCP) -> "
        f"saved {direct_bytes - cm_bytes:,}B ({savings_pct:.1f}%)",
        flush=True,
    )

    check(
        f"정량 페이로드 절감: codemode 모드({cm_bytes}B)가 direct 모드({direct_bytes}B) 대비 40% 이상 작고 개별 MCP 스키마 0개 노출",
        cm_mcp_count_t0 == 0
        and "codemode" in cm_tool_names_t0
        and "tool_search" in cm_tool_names_t0
        and cm_bytes < direct_bytes * 0.6,
        f"direct={direct_bytes}B({len(direct_tool_names)}) cm={cm_bytes}B({len(cm_tool_names_t0)})",
    )

    results = llm_cm.tool_results()

    def parse_json_from_result(text: str) -> dict | None:
        for line in text.splitlines():
            s = line.strip()
            if s.startswith("{") and s.endswith("}"):
                try:
                    return json.loads(s)
                except json.JSONDecodeError:
                    pass
        return None

    parsed_objs = [o for r in results if (o := parse_json_from_result(r)) is not None]
    r_discover = next((o for o in parsed_objs if "desc_ns_count" in o), {})
    r_recover = next((o for o in parsed_objs if "survived_after_errors" in o), {})
    r_del = next((o for o in parsed_objs if "temp_after_delete_is_undefined" in o), {})

    discover_raw = next((r for r in results if "discovered enterprise tools: 16" in r), "")
    check(
        "런타임 탐색 API: api(), searchTools(BM25), describeTool(), describeNamespace()로 16개 도구·instructions 탐색 및 console_output 기록",
        r_discover.get("has_api_text") is True
        and r_discover.get("has_search_api") is True
        and "mcp__enterprise__billing_simulate_refund" in r_discover.get("bm25_top", [])
        and r_discover.get("desc_tool_ok") is True
        and r_discover.get("desc_ns_count") == 16
        and r_discover.get("desc_ns_has_instructions") is True
        and "<console_output>" in discover_raw,
        f"obj={r_discover} raw_ok={bool(discover_raw)}",
    )

    throw_result = next((r for r in results if "SIMULATED_QUICKJS_RUNTIME_BOOM" in r), "")
    check(
        "예외 복구 1(런타임 throw): Script failed 반환 + 예외 직전 부분 출력(PARTIAL-OUTPUT-BEFORE-CRASH) 보존",
        "Script failed" in throw_result
        and "PARTIAL-OUTPUT-BEFORE-CRASH" in throw_result
        and "SIMULATED_QUICKJS_RUNTIME_BOOM" in throw_result,
        throw_result[:500],
    )

    missing_result = next((r for r in results if "does_not_exist_tool" in r), "")
    check(
        "예외 복구 2(미존재 도구 호출): Script failed로 오류 보고 후 세션이 중단되지 않고 다음 턴 계속 진행",
        "Script failed" in missing_result and "does_not_exist_tool" in missing_result,
        missing_result[:500],
    )

    check(
        "다중 턴 store()/load() 영속성 + 실패 스크립트 트랜잭션 롤백 + ALL_TOOLS(16개 반영) 확인",
        r_recover.get("survived_after_errors") is True
        and r_recover.get("all_tools_enterprise_count") == 16
        and r_recover.get("loaded_count") == 3
        and r_recover.get("loaded_top_id") == "INV-105"
        and r_recover.get("rolled_back_is_undefined") is True
        and r_recover.get("temp_before") == "cursor-turn-1"
        and r_recover.get("invoice_customer") == "umbrella"
        and r_recover.get("invoice_amount") == 12400,
        str(r_recover),
    )

    check(
        "첫 줄 // @options 헤더 정상 동작 및 store(key, undefined) 키 삭제가 다음 턴에도 영속 반영됨",
        r_del.get("temp_after_delete_is_undefined") is True
        and r_del.get("summary_still_present") == "INV-105",
        str(r_del),
    )

    bad_opt_result = next((r for r in results if "@options" in r or "first line" in r.lower()), "")
    check(
        "제약 검증: 첫 줄이 아닌 위치의 // @options 지시어는 스크립트 실행 전 오류로 거부됨",
        bool(bad_opt_result),
        str(results[-3:])[:600],
    )

    # Turn 7에서 tool_search("deploy canary health") 실행 후 마지막 요청(Turn 8)의 tools 배열에 deferred 도구가 동적 선언됨!
    last_tool_names = llm_cm.tool_names(reqs_cm[-1]) if reqs_cm else []
    check(
        "deferred 도구 동적 로딩: tool_search 호출 이후 다음 LLM 요청의 tools 배열에 mcp__enterprise__deploy_canary_health가 추가됨",
        "mcp__enterprise__deploy_canary_health" not in cm_tool_names_t0
        and "mcp__enterprise__deploy_canary_health" in last_tool_names,
        f"before={cm_tool_names_t0} after={last_tool_names}",
    )

finish()
