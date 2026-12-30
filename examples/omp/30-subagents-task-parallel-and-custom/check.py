"""OMP-30 검증: 번들 서브에이전트 추출, 커스텀 에이전트, task 설정 오버라이드, 병렬 task 서브에이전트 실실행."""
from __future__ import annotations

import json
import pathlib
import sys
from http.server import BaseHTTPRequestHandler
from typing import Any

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


class RoutingFakeLLM(FakeLLM):
    """부모 에이전트와 병렬 서브에이전트(scout, compliance-auditor) 요청을 스레드 안전하게 분기하는 FakeLLM."""

    def __init__(self) -> None:
        super().__init__(script=[], default="FALLBACK")
        self.parent_turns = 0
        self.child_turns: dict[str, int] = {}
        self.records: list[dict[str, Any]] = []
        outer = self

        class RoutingHandler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length else b"{}"
                body = json.loads(raw.decode("utf-8", errors="replace"))
                with outer._lock:
                    outer.requests.append(body)
                    reply = outer._decide(body)
                outer._send(self, body, reply)

            def log_message(self, *args: object) -> None:  # noqa: ARG002
                pass

        self.server.RequestHandlerClass = RoutingHandler

    def multi_models_yml(self) -> str:
        """부모(echo)와 task.agentModelOverrides 대상 모델(fast-scout, audit-model)을 모두 등록한다."""
        return (
            "providers:\n"
            "  fake:\n"
            f"    baseUrl: {self.base_url}\n"
            "    apiKey: demo-key\n"
            "    api: openai-completions\n"
            "    models:\n"
            "      - id: echo\n"
            "        name: echo\n"
            "        contextWindow: 128000\n"
            "        maxTokens: 8192\n"
            "      - id: fast-scout\n"
            "        name: fast-scout\n"
            "        contextWindow: 128000\n"
            "        maxTokens: 8192\n"
            "      - id: audit-model\n"
            "        name: audit-model\n"
            "        contextWindow: 128000\n"
            "        maxTokens: 8192\n"
        )

    def _decide(self, body: dict[str, Any]) -> Any:
        tools = sorted(t["function"]["name"] for t in body.get("tools", []) if "function" in t)
        if not tools:
            return "AUX-SKIP"
        model = str(body.get("model", ""))
        msgs = body.get("messages", [])
        sys_txt = "\n".join(self.message_text(m) for m in msgs if m.get("role") in ("system", "developer"))
        tool_res = [self.message_text(m) for m in msgs if m.get("role") == "tool"]

        if "[COMPLIANCE-AUDITOR-SYS]" in sys_txt:
            turn = self.child_turns.get("compliance-auditor", 0) + 1
            self.child_turns["compliance-auditor"] = turn
            self.records.append(
                {"role": "compliance-auditor", "model": model, "turn": turn, "tools": tools, "sys": sys_txt, "tool_res": tool_res}
            )
            if turn == 1:
                return ("tool", "read", {"path": "sample_app/policy.yml"})
            return "COMPLIANCE-VERDICT: policy_version=2026.1 encryption_at_rest=required (PASS)"

        if "task" not in tools:
            turn = self.child_turns.get("scout", 0) + 1
            self.child_turns["scout"] = turn
            self.records.append(
                {"role": "scout", "model": model, "turn": turn, "tools": tools, "sys": sys_txt, "tool_res": tool_res}
            )
            if turn == 1:
                return ("tool", "read", {"path": "sample_app/service.py"})
            return "SCOUT-REPORT: calculate_invoice found in sample_app/service.py"

        self.parent_turns += 1
        self.records.append(
            {"role": "parent", "model": model, "turn": self.parent_turns, "tools": tools, "sys": sys_txt, "tool_res": tool_res}
        )
        if self.parent_turns == 1:
            return (
                "tool",
                "task",
                {
                    "context": "# Goal\nRun parallel read-only code scout and compliance audit on sample_app/.",
                    "tasks": [
                        {
                            "name": "ScoutService",
                            "agent": "scout",
                            "task": "# Target\nRead sample_app/service.py and summarize exported functions.",
                            "solutionSpace": "read-only inspection of sample_app/service.py",
                        },
                        {
                            "name": "AuditPolicy",
                            "agent": "compliance-auditor",
                            "task": "# Target\nRead sample_app/policy.yml and verify encryption & secret policy.",
                            "solutionSpace": "read-only compliance audit of sample_app/policy.yml",
                        },
                    ],
                    "wake": "all",
                },
            )
        if self.parent_turns == 2:
            return "Dispatched ScoutService and AuditPolicy; awaiting auto-delivered results."
        return "AGGREGATED-PARENT-SUMMARY: both scout and compliance-auditor completed."


with OmpSandbox("omp-30") as sb:
    # 1. 번들 서브에이전트 5종 추출 검증
    unpacked_dir = sb.root / "unpacked-agents"
    proc_unpack = sb.omp(["agents", "unpack", "--dir", str(unpacked_dir), "--json"], HERE)
    check("1) omp agents unpack --json 정상 종료", proc_unpack.returncode == 0, proc_unpack.stderr[-400:])
    unpack_data = json.loads(proc_unpack.stdout)
    written_names = {pathlib.Path(p).stem for p in unpack_data.get("written", [])}
    expected_bundled = {"reviewer", "scout", "security-reviewer", "sonic", "task"}
    check(
        "2) 번들 서브에이전트 5종(reviewer, scout, security-reviewer, sonic, task) 모두 추출됨",
        expected_bundled <= written_names
        and (unpacked_dir / "scout.md").exists()
        and "---" in (unpacked_dir / "scout.md").read_text(encoding="utf-8"),
        f"written={sorted(written_names)}",
    )

    # 2. .omp/config.yml의 task 설정 로드 검증
    cfg = sb.config_list(HERE)
    check(
        "3) .omp/config.yml task.disabledAgents/maxConcurrency/agentModelOverrides 로드됨",
        cfg.get("task.disabledAgents", {}).get("value") == ["sonic"]
        and cfg.get("task.maxConcurrency", {}).get("value") == 4
        and cfg.get("task.agentModelOverrides", {}).get("value")
        == {"scout": "fake/fast-scout", "compliance-auditor": "fake/audit-model"},
        str(
            {
                k: cfg.get(k, {}).get("value")
                for k in ("task.disabledAgents", "task.maxConcurrency", "task.agentModelOverrides")
            }
        ),
    )

    # 3. render-system --tool task 반영 확인
    task_doc = sb.render_system(HERE, ["--tool", "task"])
    check(
        "4) render-system --tool task에 커스텀 compliance-auditor 노출, disabled sonic 제외, 모델 오버라이드 반영",
        "`compliance-auditor`" in task_doc
        and "`sonic`" not in task_doc
        and "fake/fast-scout" in task_doc
        and "fake/audit-model" in task_doc,
        task_doc[:600],
    )

    # 4. 실제 병렬 task 도구 호출로 scout + compliance-auditor 동시 실행
    with RoutingFakeLLM() as llm:
        sb.write_models(llm.multi_models_yml())
        proc_run = sb.omp(
            [
                "-p",
                "--mode",
                "json",
                "--no-session",
                "--no-lsp",
                "--no-title",
                "--no-judge",
                "--no-spotlight",
                "--offline",
                "--model",
                "fake/echo",
                "sample_app를 scout와 compliance-auditor로 병렬 점검해 줘",
            ],
            HERE,
            timeout=90,
        )
        check("5) 병렬 task 서브에이전트 세션 정상 종료(rc=0)", proc_run.returncode == 0, proc_run.stderr[-500:])

        parent_recs = [r for r in llm.records if r["role"] == "parent"]
        scout_recs = [r for r in llm.records if r["role"] == "scout"]
        auditor_recs = [r for r in llm.records if r["role"] == "compliance-auditor"]

        check(
            "6) 부모가 2개 서브에이전트를 스폰하고 job ID(ScoutService, AuditPolicy)를 즉시 수신함",
            len(parent_recs) >= 3
            and any("ScoutService" in txt and "AuditPolicy" in txt for txt in parent_recs[1]["tool_res"]),
            f"parent_turns={len(parent_recs)}, turn2_res={parent_recs[1]['tool_res'] if len(parent_recs) > 1 else []}",
        )

        check(
            "7) task.agentModelOverrides 런타임 라우팅 검증: parent=echo, scout=fast-scout, compliance-auditor=audit-model",
            bool(parent_recs and scout_recs and auditor_recs)
            and parent_recs[0]["model"] == "echo"
            and scout_recs[0]["model"] == "fast-scout"
            and auditor_recs[0]["model"] == "audit-model",
            f"models: parent={parent_recs[0]['model'] if parent_recs else None}, "
            f"scout={scout_recs[0]['model'] if scout_recs else None}, "
            f"auditor={auditor_recs[0]['model'] if auditor_recs else None}",
        )

        parent_tools = set(parent_recs[0]["tools"]) if parent_recs else set()
        scout_tools = set(scout_recs[0]["tools"]) if scout_recs else set()
        auditor_tools = set(auditor_recs[0]["tools"]) if auditor_recs else set()
        check(
            "8) 에이전트별 도구 표면 격리 확인: parent(전체) > scout(읽기전용 5종) > compliance-auditor(read,grep 제한)",
            {"bash", "edit", "write", "task"} <= parent_tools
            and {"read", "grep", "glob"} <= scout_tools
            and scout_tools.isdisjoint({"bash", "edit", "write", "task"})
            and {"read", "grep"} <= auditor_tools
            and auditor_tools.isdisjoint({"bash", "edit", "write", "task", "glob", "web_search"}),
            f"parent={sorted(parent_tools)}\nscout={sorted(scout_tools)}\nauditor={sorted(auditor_tools)}",
        )

        check(
            "9) 커스텀 프롬프트 주입 및 각 서브에이전트 파일 읽기 실행 확인(service.py / policy.yml)",
            len(scout_recs) >= 2
            and len(auditor_recs) >= 2
            and "[COMPLIANCE-AUDITOR-SYS]" in auditor_recs[0]["sys"]
            and any("calculate_invoice" in t for t in scout_recs[-1]["tool_res"])
            and any("encryption_at_rest" in t for t in auditor_recs[-1]["tool_res"]),
            f"scout_res={scout_recs[-1]['tool_res'] if scout_recs else []}\n"
            f"auditor_res={auditor_recs[-1]['tool_res'] if auditor_recs else []}",
        )

        parent_reqs = [r for r in llm.main_requests() if "task" in llm.tool_names(r)]
        last_parent_msgs = "\n".join(llm.message_text(m) for m in (parent_reqs[-1]["messages"] if parent_reqs else []))
        check(
            "10) async.printWake 자동 전달: 부모 최종 턴에 두 서브에이전트 결과(SCOUT-REPORT + COMPLIANCE-VERDICT)가 합산됨",
            "<system-notice>" in last_parent_msgs
            and "SCOUT-REPORT: calculate_invoice" in last_parent_msgs
            and "COMPLIANCE-VERDICT: policy_version=2026.1" in last_parent_msgs
            and "AGGREGATED-PARENT-SUMMARY" in proc_run.stdout,
            last_parent_msgs[-600:],
        )

finish()
