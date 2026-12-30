"""PI-20 검증: Streamable HTTP MCP 서버 + pi mcp add/list/remove CLI 수명주기 + Bearer 인증 + 리소스 읽기 + 재시작 복구."""
from __future__ import annotations

import json
import pathlib
import sys
import threading

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, _parse_json, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from http_mcp_server import StreamableHttpMcpServer  # noqa: E402

SECRET_TOKEN = "pi20-bearer-secret-9981"

with PiSandbox("pi-20") as sb:
    # 프로젝트 로컬(.pi/mcp.json) CLI 테스트를 임시 작업 디렉터리에서 수행해 레포를 전혀 오염시키지 않음
    proj_dir = sb.root / "proj"
    proj_dir.mkdir()

    restarted = threading.Event()
    server_holder: list[StreamableHttpMcpServer] = []

    def maybe_restart(tool_name: str, call_no: int) -> None:
        # 1차 턴의 query_metric(2번째 호출) 응답 직후 롤링 재기동(boot_id 1→2, 기존 Mcp-Session-Id 전부 만료)
        if tool_name == "query_metric" and call_no == 2 and not restarted.is_set():
            restarted.set()
            server_holder[0].rotate_boot()

    with StreamableHttpMcpServer(token=SECRET_TOKEN, boot_id=1) as srv:
        server_holder.append(srv)

        # 1. pi mcp add <name> -l --url ... --bearer-token-env-var ...
        add_proc = sb.pi(
            [
                "mcp",
                "add",
                "ops",
                "-l",
                "--url",
                srv.url,
                "--bearer-token-env-var",
                "OPS_MCP_TOKEN",
                "--exposure",
                "codemode",
                "--description",
                "Ops telemetry and incident runbooks",
            ],
            proj_dir,
        )
        local_mcp_file = proj_dir / ".pi" / "mcp.json"
        local_cfg = json.loads(local_mcp_file.read_text(encoding="utf-8")) if local_mcp_file.is_file() else {}
        ops_entry = local_cfg.get("mcpServers", {}).get("ops", {})
        check(
            "pi mcp add ops -l --url ... 가 .pi/mcp.json에 HTTP 서버 + Bearer 환경변수 헤더를 기록함",
            add_proc.returncode == 0
            and ops_entry.get("url") == srv.url
            and ops_entry.get("headers", {}).get("Authorization") == "Bearer ${OPS_MCP_TOKEN}"
            and ops_entry.get("exposure") == "codemode",
            f"rc={add_proc.returncode} stderr={add_proc.stderr} cfg={local_cfg}",
        )

        # 2. 미신뢰 프로젝트에서 pi mcp list --json은 .pi/mcp.json을 무시하고 trust 안내 note를 반환함
        untrusted_proc = sb.pi(["mcp", "list", "--json"], proj_dir, extra_env={"OPS_MCP_TOKEN": SECRET_TOKEN})
        untrusted_data = _parse_json(untrusted_proc.stdout, untrusted_proc.stderr)
        check(
            "미신뢰 프로젝트에서 pi mcp list --json은 .pi/mcp.json을 건너뛰고 trust 안내 note를 반환함",
            not any(s.get("name") == "ops" for s in untrusted_data.get("servers", []))
            and "not trusted" in str(untrusted_data.get("note", "")),
            str(untrusted_data),
        )

        # trust.json에 proj_dir 신뢰 등록 (pi mcp list CLI는 settings.defaultProjectTrust가 아니라 trust.json을 참조함)
        (sb.agent_dir / "trust.json").write_text(
            json.dumps({str(proj_dir.resolve()): True}, indent=2),
            encoding="utf-8",
        )

        # 3. 환경변수 OPS_MCP_TOKEN 미설정 시 fail-fast (exit 1, 서버 연결 실패)
        missing_auth_proc = sb.pi(["mcp", "list", "--json"], proj_dir)
        missing_auth_json = _parse_json(missing_auth_proc.stdout, missing_auth_proc.stderr)
        missing_srv = next((s for s in missing_auth_json.get("servers", []) if s.get("name") == "ops"), {})
        check(
            "OPS_MCP_TOKEN 환경변수 누락 시 pi mcp list --json이 exit 1로 즉시 실패(미연결) 보고함",
            missing_auth_proc.returncode == 1 and missing_srv.get("state") == "failed",
            f"rc={missing_auth_proc.returncode} srv={missing_srv}",
        )

        # 4. 잘못된 Bearer 토큰 전송 시 서버 HTTP 401 거부 → pi mcp list --json exit 1 + 인증 오류 메시지
        bad_auth_proc = sb.pi(["mcp", "list", "--json"], proj_dir, extra_env={"OPS_MCP_TOKEN": "wrong-token"})
        bad_auth_json = _parse_json(bad_auth_proc.stdout, bad_auth_proc.stderr)
        bad_srv = next((s for s in bad_auth_json.get("servers", []) if s.get("name") == "ops"), {})
        check(
            "잘못된 Bearer 토큰 시 서버가 HTTP 401로 거부하고 pi mcp list --json이 exit 1 + 인증 오류를 보고함",
            bad_auth_proc.returncode == 1
            and bad_srv.get("state") == "failed"
            and "authentication" in str(bad_srv.get("error", "")).lower()
            and srv.unauthorized_count >= 1,
            f"rc={bad_auth_proc.returncode} unauth={srv.unauthorized_count} srv={bad_srv}",
        )

        # 5. 유효한 Bearer 토큰 → HTTP 200 연결 성공 + 2개 도구 + resources: true 인식
        ok_proc = sb.pi(["mcp", "list", "--json"], proj_dir, extra_env={"OPS_MCP_TOKEN": SECRET_TOKEN})
        ok_json = _parse_json(ok_proc.stdout, ok_proc.stderr)
        ok_srv = next((s for s in ok_json.get("servers", []) if s.get("name") == "ops"), {})
        tool_names_listed = set(ok_srv.get("tools", []))
        check(
            "유효한 Bearer 토큰으로 pi mcp list --json 연결 성공(exit 0), 2개 도구 및 resources:true 인식",
            ok_proc.returncode == 0
            and ok_srv.get("state") == "connected"
            and {"server_status", "query_metric"}.issubset(tool_names_listed)
            and ok_srv.get("resources") is True,
            f"rc={ok_proc.returncode} srv={ok_srv}",
        )

        # 6~10. 실제 pi 세션(FakeLLM + codemode): HTTP 도구 호출 + 서버 재시작 후 자동 재연결 + MCP 리소스 읽기
        init_before_session = srv.initialize_count
        srv.on_after_tool_call = maybe_restart

        script_turn1 = """
const st = await tools.mcp__ops__server_status({});
const metric = await tools.mcp__ops__query_metric({ service: "payment", metric: "latency_p99" });
return {
  turn: 1,
  status: st.structuredContent ?? JSON.parse(st.content[0].text),
  metric: metric.structuredContent ?? JSON.parse(metric.content[0].text)
};
""".strip()

        script_turn2 = """
// 1차 턴 직후 서버가 실제 재기동되어 기존 Mcp-Session-Id가 HTTP 404 만료됨 -> 자동 재초기화 후 boot_id=2 응답
const st2 = await tools.mcp__ops__server_status({});
const resList = await tools.list_mcp_resources({ server: "ops" });
const runbook = await tools.read_mcp_resource({ server: "ops", uri: "ops://runbooks/payment-timeout" });
const slo = await tools.read_mcp_resource({ server: "ops", uri: "ops://config/slo.json" });
return {
  turn: 2,
  status_after_restart: st2.structuredContent ?? JSON.parse(st2.content[0].text),
  resource_uris: resList.resources.map((r) => r.uri),
  runbook_text: runbook.contents[0].text,
  slo_payment_p99_max: JSON.parse(slo.contents[0].text).payment.p99_ms_max
};
""".strip()

        proc, events, llm = sb.run_scripted(
            [
                ("tool", "codemode", {"code": script_turn1}),
                ("tool", "codemode", {"code": script_turn2}),
                "HTTP-MCP-DONE",
            ],
            "ops HTTP MCP 서버 상태·메트릭을 조회하고 런북·SLO 리소스를 읽어줘.",
            proj_dir,
            approve=True,
            extra_env={"OPS_MCP_TOKEN": SECRET_TOKEN},
        )
        check("HTTP MCP + codemode 다중 턴 세션 정상 종료", proc.returncode == 0, proc.stderr[-500:])

        results = llm.tool_results()
        all_results_text = "\n".join(results)
        compact = all_results_text.replace(" ", "")

        check(
            "1차 턴: HTTP MCP server_status(boot_id=1) 및 query_metric(payment latency_p99=482.5) 조회 성공",
            '"boot_id":1' in compact and '"session_id":"boot1-' in compact and "482.5" in compact,
            all_results_text[:700],
        )

        check(
            "1차 턴 직후 서버 롤링 재기동(boot_id 1→2, 세션 테이블 초기화) 및 만료 세션 HTTP 404 발생",
            restarted.is_set() and srv.boot_id == 2 and srv.expired_session_count >= 1,
            f"restarted={restarted.is_set()} boot_id={srv.boot_id} expired={srv.expired_session_count}",
        )

        check(
            "재시작 복구(reconnect): HTTP 404 세션 만료를 자동 감지해 재초기화하고 boot_id=2 응답 수신",
            '"boot_id":2' in compact
            and '"session_id":"boot2-' in compact
            and (srv.initialize_count - init_before_session) >= 2,
            f"session_inits={srv.initialize_count - init_before_session} expired={srv.expired_session_count} "
            f"results={all_results_text[-800:]}",
        )

        check(
            "MCP 리소스 목록 조회(list_mcp_resources) 및 2종 리소스 읽기(runbook + slo.json) 성공",
            "ops://runbooks/payment-timeout" in all_results_text
            and "ops://config/slo.json" in all_results_text
            and "Payment Timeout Runbook" in all_results_text
            and "PG_FALLBACK=1" in all_results_text
            and '"slo_payment_p99_max":300' in compact
            and srv.resource_read_count >= 2,
            f"res_reads={srv.resource_read_count} results={all_results_text[-800:]}",
        )

        # 11. 실제 소켓 완전 재기동(stop → 동일 포트 재바인딩, boot_id 2→3) 후에도 동일 URL로 즉시 재연결 확인
        new_boot = srv.restart()
        rebind_proc = sb.pi(["mcp", "list", "--json"], proj_dir, extra_env={"OPS_MCP_TOKEN": SECRET_TOKEN})
        rebind_json = _parse_json(rebind_proc.stdout, rebind_proc.stderr)
        rebind_srv = next((s for s in rebind_json.get("servers", []) if s.get("name") == "ops"), {})
        check(
            "소켓 완전 재기동(stop→동일 포트 재바인딩, boot_id=3) 후에도 pi mcp list --json 재연결 성공",
            new_boot == 3 and rebind_proc.returncode == 0 and rebind_srv.get("state") == "connected",
            f"boot={new_boot} rc={rebind_proc.returncode} srv={rebind_srv}",
        )

        # 12. pi mcp remove ops -l 로 로컬 설정에서 제거 확인
        rm_proc = sb.pi(["mcp", "remove", "ops", "-l"], proj_dir)
        after_cfg = json.loads(local_mcp_file.read_text(encoding="utf-8")) if local_mcp_file.is_file() else {}
        after_list_proc = sb.pi(["mcp", "list", "--json"], proj_dir, extra_env={"OPS_MCP_TOKEN": SECRET_TOKEN})
        after_list = _parse_json(after_list_proc.stdout, after_list_proc.stderr)
        check(
            "pi mcp remove ops -l 실행 후 .pi/mcp.json 및 pi mcp list --json에서 ops가 제거됨",
            rm_proc.returncode == 0
            and "ops" not in after_cfg.get("mcpServers", {})
            and not any(s.get("name") == "ops" for s in after_list.get("servers", [])),
            f"rm_rc={rm_proc.returncode} cfg={after_cfg} list={after_list}",
        )

finish()
