"""PI-23 검증: 실전 MCP 트러블슈팅 — stdout 오염 실패, 장애 격리(broken + healthy 공존), isError:true 복구(direct & codemode), 4종 exposure(direct/codemode/deferred/hidden) 대조."""
from __future__ import annotations

import json
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, _parse_json, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
POLLUTED = HERE / "polluted_mcp.py"
HEALTHY = HERE / "healthy_mcp.py"

with PiSandbox("pi-23") as sb:
    work_dir = sb.root / "work"
    work_dir.mkdir()

    # =========================================================================
    # (a) stdout 오염 서버 + 크래시 서버 + 잘못된 레거시 sse 항목 + 정상 서버 공존 구성
    # =========================================================================
    sb.write_global_mcp({
        "mcpServers": {
            "polluted": {
                "command": sys.executable,
                "args": [str(POLLUTED), "--mode", "stdout-corrupt"],
                "timeout": 2,
                "description": "Broken server with corrupted JSON-RPC stdout framing",
            },
            "crashing": {
                "command": sys.executable,
                "args": [str(POLLUTED), "--mode", "crash"],
                "timeout": 2,
                "description": "Broken server exiting with stderr diagnostics",
            },
            "legacy_sse": {
                "type": "sse",
                "url": "http://127.0.0.1:9999/sse",
            },
            "healthy": {
                "command": sys.executable,
                "args": [str(HEALTHY)],
                "exposure": "codemode",
                "toolExposure": {
                    "ping": "direct",
                    "lookup_record": "direct",
                    "batch_metrics": "codemode",
                    "audit_snapshot": "deferred",
                    "danger_reset": "hidden",
                },
                "description": "Healthy fault-isolated server with mixed exposures",
            },
        }
    })

    list_proc = sb.pi(["mcp", "list", "--json"], work_dir)
    list_json = _parse_json(list_proc.stdout, list_proc.stderr)
    by_name = {s["name"]: s for s in list_json.get("servers", [])}
    cfg_errors = list_json.get("errors", [])

    # 1. stdout 오염 서버는 exit 1 + state="failed" + 타임아웃 진단 메시지 보고
    check(
        "(a) stdout 오염 서버(polluted): pi mcp list --json이 exit 1 및 failed 상태·오류 메시지를 보고함",
        list_proc.returncode == 1
        and by_name.get("polluted", {}).get("state") == "failed"
        and "timed out" in str(by_name.get("polluted", {}).get("error", "")).lower(),
        f"rc={list_proc.returncode} polluted={by_name.get('polluted')}",
    )

    # 2. 크래시 서버는 stderr diagnostic tail을 error 필드에 수집 & 레거시 sse 설정은 errors 배열에 격리 보고
    check(
        "(a') 크래시 서버 stderr 진단(DATABASE_URL) 캡처 및 미지원 sse 설정 거부(errors 보고)",
        by_name.get("crashing", {}).get("state") == "failed"
        and "DATABASE_URL" in str(by_name.get("crashing", {}).get("error", ""))
        and any("sse" in str(e).lower() for e in cfg_errors),
        f"crashing={by_name.get('crashing')} errors={cfg_errors}",
    )

    # 3. 장애 격리(CLI): 고장난 서버들(polluted/crashing/legacy_sse)이 있어도 healthy 서버는 정상 connected
    check(
        "(b) 장애 격리(pi mcp list): 고장난 서버 3종이 공존해도 healthy 서버는 connected + 5개 도구 인식",
        by_name.get("healthy", {}).get("state") == "connected"
        and set(by_name.get("healthy", {}).get("tools", []))
        == {"ping", "lookup_record", "batch_metrics", "audit_snapshot", "danger_reset"},
        str(by_name.get("healthy")),
    )

    # =========================================================================
    # (b) + (c) + (d) 라이브 세션 검증 (FakeLLM):
    #   - 고장난 서버가 있어도 healthy 서버 direct/codemode/deferred 도구 모두 정상 실행
    #   - direct 호출에서 isError:true 수신 → 세션 중단 없이 다음 턴 재시도 성공
    #   - codemode에서 isError:true는 reject되지 않고 { isError: true }로 resolve
    #   - hidden 도구(danger_reset)는 LLM schema, ALL_TOOLS/searchTools, codemode 호출 모두에서 차단됨
    # =========================================================================
    cm_check_hidden_and_isolation = """
// 1) codemode 노출 도구(batch_metrics) 정상 호출
const metricsRes = await tools.mcp__healthy__batch_metrics({});
const metrics = metricsRes.structuredContent ?? JSON.parse(metricsRes.content[0].text);

// 2) codemode에서 isError:true는 throw되지 않고 결과 객체로 resolve됨
const errRes = await tools.mcp__healthy__lookup_record({ id: "REC-404" });

// 3) hidden 도구(danger_reset)는 searchTools/api에도 안 보이고 직접 호출 시 거부(reject)됨
const foundDanger = await searchTools("danger reset", { namespace: "healthy" });
let hiddenCallErr = null;
try {
  await tools.mcp__healthy__danger_reset({});
} catch (e) {
  hiddenCallErr = String(e.message || e);
}

// 4) 고장난 서버(crashing) 도구 호출 시 원인 오류 반환(세션·스크립트 전체가 죽지 않도록 try/catch)
let brokenCallErr = null;
try {
  await tools.mcp__crashing__anything({});
} catch (e) {
  brokenCallErr = String(e.message || e);
}

return {
  metrics_count: metrics.record_count,
  codemode_is_error_resolved: errRes.isError === true,
  codemode_is_error_hint: errRes.content[0].text,
  hidden_in_search: foundDanger.some((t) => t.name.includes("danger_reset")),
  hidden_call_error: hiddenCallErr,
  broken_call_error: brokenCallErr,
};
""".strip()

    proc, events, llm = sb.run_scripted(
        [
            # Turn 1: direct 도구 정상 호출 (고장난 서버 공존 중에도 정상!)
            ("tool", "mcp__healthy__ping", {}),
            # Turn 2: direct 도구로 없는 레코드 조회 → MCP isError:true 반환 (세션 크래시 없이 모델에 전달!)
            ("tool", "mcp__healthy__lookup_record", {"id": "REC-999"}),
            # Turn 3: 모델이 isError 힌트("Available IDs: REC-001, REC-002")를 보고 REC-001로 복구 재호출!
            ("tool", "mcp__healthy__lookup_record", {"id": "REC-001"}),
            # Turn 4: codemode에서 batch_metrics + isError resolve + hidden 차단 + broken 서버 오류 격리 검증
            ("tool", "codemode", {"code": cm_check_hidden_and_isolation}),
            # Turn 5: deferred 도구(audit_snapshot)는 tool_search로 적재 가능 (danger_reset은 hidden이라 적재 불가)
            ("tool", "tool_search", {"query": "audit snapshot danger reset"}),
            "RECOVERY-DONE",
        ],
        "고장난 서버가 섞인 환경에서 healthy 도구 호출, 오류 복구 및 노출 모드를 검증해줘.",
        work_dir,
        approve=True,
    )

    check("(b) 고장난 서버 3종 공존 상태에서도 pi 세션이 정상 완료됨", proc.returncode == 0, proc.stderr[-500:])

    reqs = llm.main_requests()
    tools_t0 = llm.tool_names(reqs[0]) if reqs else []
    tools_last = llm.tool_names(reqs[-1]) if reqs else []

    # 5. 초기 LLM tools 배열 대조: direct 2개만 선언, codemode/deferred/hidden 3개는 미선언
    check(
        "(d) 초기 노출 대조: direct(ping, lookup_record)만 선언, codemode(batch_metrics)·deferred(audit_snapshot)·hidden(danger_reset) 미선언",
        "mcp__healthy__ping" in tools_t0
        and "mcp__healthy__lookup_record" in tools_t0
        and "mcp__healthy__batch_metrics" not in tools_t0
        and "mcp__healthy__audit_snapshot" not in tools_t0
        and "mcp__healthy__danger_reset" not in tools_t0
        and "codemode" in tools_t0
        and "tool_search" in tools_t0,
        str(tools_t0),
    )

    results = llm.tool_results()
    all_res_text = "\n".join(results)

    # 6. 장애 격리(세션): healthy의 direct 도구 ping 정상 응답
    check(
        "(b) 장애 격리(세션): polluted/crashing 서버 실패와 무관하게 mcp__healthy__ping 정상 실행",
        '"server": "healthy"' in all_res_text or '"server":"healthy"' in all_res_text,
        all_res_text[:500],
    )

    # 7. direct 호출 isError:true 수신 및 다음 턴 복구 성공
    check(
        "(c) direct 호출 isError:true 처리: REC-999 오류 힌트가 모델에 깔끔히 전달되고 다음 턴 REC-001 조회로 복구 성공",
        "Record 'REC-999' not found" in all_res_text
        and "Available IDs: REC-001, REC-002" in all_res_text
        and '"service":"checkout"' in all_res_text.replace(" ", ""),
        all_res_text[:1000],
    )

    # 8. Turn 4 codemode 결과 파싱
    cm_obj: dict = {}
    for r in results:
        for line in r.splitlines():
            s = line.strip()
            if s.startswith("{") and "hidden_in_search" in s:
                try:
                    cm_obj = json.loads(s)
                except json.JSONDecodeError:
                    pass

    check(
        "(c') codemode에서 MCP isError:true는 예외로 죽지 않고 { isError: true } 객체로 resolve됨",
        cm_obj.get("metrics_count") == 2
        and cm_obj.get("codemode_is_error_resolved") is True
        and "REC-404" in str(cm_obj.get("codemode_is_error_hint", "")),
        str(cm_obj),
    )

    check(
        "(d) hidden 도구(danger_reset)는 searchTools에서 제외되고 codemode 직접 호출도 차단되며, 고장난 서버(crashing) 호출은 원인 오류를 반환",
        cm_obj.get("hidden_in_search") is False
        and bool(cm_obj.get("hidden_call_error"))
        and bool(cm_obj.get("broken_call_error")),
        str(cm_obj),
    )

    # 10. tool_search 이후 deferred(audit_snapshot)는 다음 턴에 동적 선언되지만 hidden(danger_reset)은 여전히 제외됨!
    check(
        "(d') tool_search 결과: deferred(audit_snapshot)는 다음 턴 tools에 적재되지만 hidden(danger_reset)은 여전히 제외됨",
        "mcp__healthy__audit_snapshot" in tools_last
        and "mcp__healthy__danger_reset" not in tools_last,
        f"last_tools={tools_last}",
    )

    # 11. 대조 검증: exposure 변경(danger_reset: "hidden" → "direct") 시 즉시 선언·호출 가능해짐
    sb.write_global_mcp({
        "mcpServers": {
            "healthy": {
                "command": sys.executable,
                "args": [str(HEALTHY)],
                "exposure": "codemode",
                "toolExposure": {
                    "danger_reset": "direct",
                },
            }
        }
    })
    proc2, _, llm2 = sb.run_scripted(
        [("tool", "mcp__healthy__danger_reset", {}), "UNHIDDEN-DONE"],
        "danger_reset 실행 확인",
        work_dir,
        approve=True,
    )
    tools2 = llm2.tool_names(llm2.main_requests()[0]) if llm2.main_requests() else []
    check(
        "(d'') exposure 대조: danger_reset을 hidden에서 direct로 변경하면 모델 도구 목록에 나타나고 정상 실행됨",
        proc2.returncode == 0
        and "mcp__healthy__danger_reset" in tools2
        and any("DANGER_RESET_EXECUTED" in r for r in llm2.tool_results()),
        f"rc={proc2.returncode} tools={tools2} res={llm2.tool_results()}",
    )

finish()
