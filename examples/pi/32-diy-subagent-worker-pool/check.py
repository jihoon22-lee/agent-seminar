"""PI-32 검증: Pi Minimal Core 철학 기반 DIY 병렬 읽기 전용 서브에이전트 워커 풀(delegate_workers) 검증."""
from __future__ import annotations

import json
import pathlib
import sys
from http.server import BaseHTTPRequestHandler
from typing import Any

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import PiSandbox, _parse_jsonl, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


class RoutingFakeLLM(FakeLLM):
    """부모 세션과 병렬 자식 워커 2개의 동시 HTTP 요청을 역할별로 결정적 라우팅하는 FakeLLM 확장."""

    def __init__(self, scripts_by_bucket: dict[str, list[Any]], default: str = "FALLBACK-REPLY"):
        super().__init__(script=[], default=default)
        self.scripts_by_bucket = {k: list(v) for k, v in scripts_by_bucket.items()}
        self.routed_requests: list[tuple[str, dict[str, Any]]] = []
        outer = self

        class RoutingHandler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length else b"{}"
                body = json.loads(raw.decode("utf-8", errors="replace"))
                with outer._lock:
                    outer.requests.append(body)
                    bucket = outer._classify_bucket(body)
                    outer.routed_requests.append((bucket, body))
                    queue_list = outer.scripts_by_bucket.get(bucket, [])
                    reply = queue_list.pop(0) if (queue_list and body.get("tools")) else outer.default
                    # _send 내부의 _call_counter 증분을 락 안에서 안전하게 처리한다.
                    outer._send(self, body, reply)

            def log_message(self, *args):  # noqa: ARG002
                pass

        self.server.RequestHandlerClass = RoutingHandler

    def _classify_bucket(self, body: dict[str, Any]) -> str:
        tool_names = set(self.tool_names(body))
        if "delegate_workers" in tool_names:
            return "parent"
        blob = json.dumps(body.get("messages", []), ensure_ascii=False)
        if "security-auditor" in blob:
            return "security-auditor"
        if "perf-reviewer" in blob:
            return "perf-reviewer"
        return "other"

    def bucket_requests(self, bucket: str) -> list[dict[str, Any]]:
        return [req for b, req in self.routed_requests if b == bucket and req.get("tools")]


scripts = {
    "parent": [
        (
            "tool",
            "delegate_workers",
            {
                "tasks": [
                    {
                        "role": "security-auditor",
                        "prompt": "src/auth.py의 하드코딩 비밀키 및 인증 취약점을 감사하라.",
                    },
                    {
                        "role": "perf-reviewer",
                        "prompt": "src/worker.py의 성능 병목(N+1 조회, 무한 재시도)을 점검하라.",
                    },
                ]
            },
        ),
        "PARENT-AGGREGATED-REPORT: security(auth.py) + perf(worker.py) complete",
    ],
    "security-auditor": [
        ("tool", "read", {"path": "src/auth.py"}),
        "SECURITY-FINDING: hardcoded DEBUG_ADMIN_TOKEN in src/auth.py",
    ],
    "perf-reviewer": [
        ("tool", "read", {"path": "src/worker.py"}),
        "PERF-FINDING: N+1 fetch_user_profile loop and unbounded while True retry in src/worker.py",
    ],
}

with PiSandbox("pi-32") as sb, RoutingFakeLLM(scripts) as llm:
    sb.write_models(llm.pi_models_json())
    proc = sb.pi(
        [
            "--agent-dir", str(sb.agent_dir),
            "--no-session",
            "--offline",
            "--approve",
            "-p",
            "--mode", "json",
            "--model", "fake/echo",
            "보안 감사 워커와 성능 리뷰 워커를 병렬로 실행해 src/를 분석하고 통합 리포트를 작성해 줘",
        ],
        HERE,
        timeout=90,
    )
    events = _parse_jsonl(proc.stdout)

    parent_reqs = llm.bucket_requests("parent")
    sec_reqs = llm.bucket_requests("security-auditor")
    perf_reqs = llm.bucket_requests("perf-reviewer")

    check(
        "부모 에이전트 정상 종료(exit 0) 및 2턴(위임 -> 통합 응답) 수행",
        proc.returncode == 0 and len(parent_reqs) == 2,
        f"rc={proc.returncode} parent_turns={len(parent_reqs)} stderr={proc.stderr[-500:]}",
    )

    parent_tools = llm.tool_names(parent_reqs[0]) if parent_reqs else []
    check(
        "부모 세션에 커스텀 도구 delegate_workers가 정상 등록·노출됨",
        "delegate_workers" in parent_tools,
        f"parent_tools={parent_tools}",
    )

    check(
        "병렬 자식 워커 2명(security-auditor, perf-reviewer)이 각각 독립 프로세스로 2턴씩 실행됨",
        len(sec_reqs) == 2 and len(perf_reqs) == 2,
        f"sec_turns={len(sec_reqs)} perf_turns={len(perf_reqs)}",
    )

    # (a) 자식 워커 읽기 전용 격리 검증
    expected_ro = ["find", "grep", "ls", "read"]
    sec_tool_sets = [llm.tool_names(r) for r in sec_reqs]
    perf_tool_sets = [llm.tool_names(r) for r in perf_reqs]
    forbidden = {"bash", "write", "edit", "delegate_workers"}
    check(
        "(a) 자식 워커 읽기 전용 격리: 두 워커 모두 read/grep/find/ls만 보유 (bash/write/edit/재귀 위임 전면 차단)",
        bool(sec_tool_sets)
        and bool(perf_tool_sets)
        and all(ts == expected_ro for ts in sec_tool_sets + perf_tool_sets)
        and all(not (set(ts) & forbidden) for ts in sec_tool_sets + perf_tool_sets),
        f"sec={sec_tool_sets} perf={perf_tool_sets}",
    )

    # 실제 파일 읽기 도구 결과 확인
    sec_blob = json.dumps(sec_reqs, ensure_ascii=False)
    perf_blob = json.dumps(perf_reqs, ensure_ascii=False)
    check(
        "security-auditor 워커가 실제로 src/auth.py를 읽어 DEBUG_ADMIN_TOKEN을 확인함",
        "DEBUG_ADMIN_TOKEN" in sec_blob and "src/auth.py" in sec_blob,
        sec_blob[:500],
    )
    check(
        "perf-reviewer 워커가 실제로 src/worker.py를 읽어 fetch_user_profile N+1 루프를 확인함",
        "fetch_user_profile" in perf_blob and "src/worker.py" in perf_blob,
        perf_blob[:500],
    )

    # (b) & (c) 부모의 다음 턴 role=tool 메시지에 집계된 구조화 리포트가 도달했는지 검증
    parent_tool_msgs = [
        llm.message_text(m)
        for m in (parent_reqs[1].get("messages", []) if len(parent_reqs) > 1 else [])
        if m.get("role") == "tool"
    ]
    report_obj: dict[str, Any] = {}
    if parent_tool_msgs:
        try:
            report_obj = json.loads(parent_tool_msgs[-1])
        except json.JSONDecodeError:
            report_obj = {}

    results_list = report_obj.get("results", [])
    by_role = {r.get("role"): r for r in results_list if isinstance(r, dict)}
    check(
        "(b) 두 워커가 모두 status='ok'(exitCode=0)로 서로 다른 분석 결과를 반환함",
        report_obj.get("totalWorkers") == 2
        and report_obj.get("succeeded") == 2
        and "SECURITY-FINDING" in str(by_role.get("security-auditor", {}).get("finding", ""))
        and "PERF-FINDING" in str(by_role.get("perf-reviewer", {}).get("finding", ""))
        and by_role.get("security-auditor", {}).get("finding") != by_role.get("perf-reviewer", {}).get("finding"),
        str(report_obj)[:600],
    )
    check(
        "(b) 각 워커의 JSONL 파싱 메타데이터(toolsUsed=['read'], turns=2, allowedTools)가 정확히 집계됨",
        by_role.get("security-auditor", {}).get("toolsUsed") == ["read"]
        and by_role.get("perf-reviewer", {}).get("toolsUsed") == ["read"]
        and by_role.get("security-auditor", {}).get("turns") == 2
        and by_role.get("perf-reviewer", {}).get("turns") == 2,
        str(by_role)[:600],
    )
    check(
        "(c) 부모 세션의 다음 LLM 턴과 최종 JSONL 출력에 두 워커의 통합 보고가 반영됨",
        any(
            "SECURITY-FINDING" in msg and "PERF-FINDING" in msg
            for msg in parent_tool_msgs
        )
        and any(
            e.get("type") == "message_end"
            and e.get("message", {}).get("role") == "assistant"
            and "PARENT-AGGREGATED-REPORT" in json.dumps(e.get("message"), ensure_ascii=False)
            for e in events
        ),
        str(parent_tool_msgs)[:500],
    )

finish()
