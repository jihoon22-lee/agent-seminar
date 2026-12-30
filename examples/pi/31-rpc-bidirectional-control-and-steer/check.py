"""PI-31 검증: pi --mode rpc 양방향 JSONL 제어 클라이언트 (id 상관관계, bash 스트리밍, steer, 멀티턴, new_session, EOF 종료)."""
from __future__ import annotations

import json
import pathlib
import queue
import subprocess
import sys
import threading
import time
from typing import Any

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


class PiRpcClient:
    """LF-프레이밍 기반 양방향 Pi RPC 클라이언트 (백그라운드 stdout 리더 + id 상관관계)."""

    def __init__(self, cmd: list[str], cwd: pathlib.Path, env: dict[str, str]):
        # rpc.md 권장대로 바이너리 파이프를 LF(\n) 기준으로만 분리해 U+2028/U+2029 오분리를 방지한다.
        self.proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        self._records: queue.Queue[dict[str, Any] | None] = queue.Queue()
        self.stderr_chunks: list[str] = []
        self._reader_thread = threading.Thread(target=self._read_stdout, daemon=True)
        self._stderr_thread = threading.Thread(target=self._read_stderr, daemon=True)
        self._reader_thread.start()
        self._stderr_thread.start()

    def _read_stdout(self) -> None:
        assert self.proc.stdout is not None
        while True:
            raw = self.proc.stdout.readline()
            if not raw:
                self._records.put(None)
                return
            line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            if not line:
                continue
            self._records.put(json.loads(line))

    def _read_stderr(self) -> None:
        assert self.proc.stderr is not None
        while True:
            chunk = self.proc.stderr.read(4096)
            if not chunk:
                return
            self.stderr_chunks.append(chunk.decode("utf-8", errors="replace"))

    def send(self, payload: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        data = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        self.proc.stdin.write(data)
        self.proc.stdin.flush()

    def next_record(self, timeout: float = 20.0) -> dict[str, Any]:
        rec = self._records.get(timeout=timeout)
        if rec is None:
            raise EOFError(f"RPC stdout closed unexpectedly; stderr={''.join(self.stderr_chunks)[-400:]}")
        return rec

    def call(self, req_id: str, cmd_type: str, timeout: float = 20.0, **kwargs: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """명령을 전송하고 동일한 id의 response가 도착할 때까지 중간 이벤트와 함께 수집한다."""
        self.send({"id": req_id, "type": cmd_type, **kwargs})
        events: list[dict[str, Any]] = []
        deadline = time.monotonic() + timeout
        while True:
            remaining = max(0.1, deadline - time.monotonic())
            rec = self.next_record(timeout=remaining)
            if rec.get("type") == "response" and rec.get("id") == req_id:
                return rec, events
            events.append(rec)

    def close_and_wait(self, timeout: float = 15.0) -> int:
        if self.proc.stdin and not self.proc.stdin.closed:
            self.proc.stdin.close()
        rc = self.proc.wait(timeout=timeout)
        self._reader_thread.join(timeout=2.0)
        self._stderr_thread.join(timeout=2.0)
        return rc


with PiSandbox("pi-31") as sb, FakeLLM(
    script=[
        ("tool", "bash", {"command": "python3 -c \"import time; time.sleep(0.35); print('DIAG-STEP-OK')\""}),
        ("tool", "read", {"path": "service.yaml"}),
        "RPC-MULTI-TURN-COMPLETE",
    ]
) as llm:
    # reasoning 지원 모델(fake/echo)과 일반 모델(fake/fast) 두 개를 등록해
    # get_available_models와 set_thinking_level("high")을 실제로 검증한다.
    models_cfg = {
        "providers": {
            "fake": {
                "baseUrl": llm.base_url,
                "apiKey": "demo-key",
                "api": "openai-completions",
                "models": [
                    {
                        "id": "echo",
                        "name": "Fake Reasoner",
                        "reasoning": True,
                        "contextWindow": 128000,
                        "maxTokens": 8192,
                        "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0},
                    },
                    {
                        "id": "fast",
                        "name": "Fake Fast",
                        "reasoning": False,
                        "contextWindow": 64000,
                        "maxTokens": 4096,
                        "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0},
                    },
                ],
            }
        }
    }
    sb.write_models(models_cfg)

    cmd = [
        sb.bin,
        "--agent-dir", str(sb.agent_dir),
        "--no-session",
        "--offline",
        "--no-approve",
        "--mode", "rpc",
        "--model", "fake/echo",
    ]
    client = PiRpcClient(cmd, HERE, sb.env)
    try:
        # 1. get_state
        res_state, _ = client.call("req-01-state", "get_state")
        state_data = res_state.get("data", {})
        initial_sid = state_data.get("sessionId")
        check(
            "RPC get_state: id 상관관계·성공 응답 및 초기 모델(fake/echo) 확인",
            res_state.get("id") == "req-01-state"
            and res_state.get("command") == "get_state"
            and res_state.get("success") is True
            and state_data.get("model", {}).get("id") == "echo"
            and state_data.get("isStreaming") is False
            and bool(initial_sid),
            str(res_state)[:500],
        )

        # 2. get_available_models
        res_models, _ = client.call("req-02-models", "get_available_models")
        model_ids = [m.get("id") for m in res_models.get("data", {}).get("models", [])]
        check(
            "RPC get_available_models: 등록된 두 모델(echo, fast) 조회 성공",
            res_models.get("id") == "req-02-models"
            and res_models.get("success") is True
            and "echo" in model_ids
            and "fast" in model_ids,
            f"model_ids={model_ids} res={str(res_models)[:300]}",
        )

        # 3. set_thinking_level -> high (reasoning: true 모델에서 실제 레벨 변경 및 이벤트 확인)
        res_think, ev_think = client.call("req-03-think", "set_thinking_level", level="high")
        res_state_after_think, _ = client.call("req-03b-state", "get_state")
        check(
            "RPC set_thinking_level(high): 성공 응답 및 get_state.thinkingLevel == 'high' 반영",
            res_think.get("id") == "req-03-think"
            and res_think.get("success") is True
            and res_state_after_think.get("data", {}).get("thinkingLevel") == "high",
            f"res_think={res_think} ev_think={ev_think} state={res_state_after_think.get('data', {}).get('thinkingLevel')}",
        )

        # 4. bash: RPC 직접 셸 실행 + bash_execution_update id 상관관계 확인
        res_bash, ev_bash = client.call(
            "req-04-bash",
            "bash",
            command="echo RPC-BASH-LINE-1 && echo RPC-BASH-LINE-2",
        )
        bash_updates = [e for e in ev_bash if e.get("type") == "bash_execution_update"]
        bash_data = res_bash.get("data", {})
        check(
            "RPC bash: 직접 셸 실행 성공(exitCode=0) 및 bash_execution_update 스트림 id 상관관계 확인",
            res_bash.get("id") == "req-04-bash"
            and res_bash.get("success") is True
            and bash_data.get("exitCode") == 0
            and "RPC-BASH-LINE-1" in bash_data.get("output", "")
            and "RPC-BASH-LINE-2" in bash_data.get("output", "")
            and len(bash_updates) >= 1
            and all(u.get("id") == "req-04-bash" for u in bash_updates),
            f"bash_data={bash_data} updates={bash_updates}",
        )

        # 5. prompt + 실행 중 동적 steer 삽입 + 이벤트 스트림 완전 수집
        res_prompt, pre_events = client.call(
            "req-05-prompt",
            "prompt",
            message="진단 스크립트를 실행하고 service.yaml을 확인해 줘",
        )
        check(
            "RPC prompt: 즉시 접수 응답(success=true, disposition='started') 수신",
            res_prompt.get("id") == "req-05-prompt"
            and res_prompt.get("success") is True
            and res_prompt.get("data", {}).get("disposition") == "started",
            str(res_prompt),
        )

        stream_events: list[dict[str, Any]] = list(pre_events)
        steer_sent = False
        steer_response: dict[str, Any] | None = None
        deadline = time.monotonic() + 30.0
        while time.monotonic() < deadline:
            rec = client.next_record(timeout=max(0.5, deadline - time.monotonic()))
            if rec.get("type") == "response" and rec.get("id") == "req-06-steer":
                steer_response = rec
                continue
            stream_events.append(rec)
            # 첫 번째 도구(bash)가 실행 중인 시점에 양방향 steer 명령을 실시간으로 주입!
            if (
                not steer_sent
                and rec.get("type") == "tool_execution_start"
                and rec.get("toolName") == "bash"
            ):
                client.send({"id": "req-06-steer", "type": "steer", "message": "STEER-CHECK-BILLING-SLA"})
                steer_sent = True
            if rec.get("type") == "agent_settled":
                break

        event_types = [e.get("type") for e in stream_events]
        tool_starts = [e.get("toolName") for e in stream_events if e.get("type") == "tool_execution_start"]
        tool_ends = [e for e in stream_events if e.get("type") == "tool_execution_end"]
        check(
            "RPC 실시간 이벤트 스트림: agent_start -> tool_execution_start/end(bash, read) -> agent_end -> agent_settled 완주",
            "agent_start" in event_types
            and "tool_execution_start" in event_types
            and "tool_execution_end" in event_types
            and "agent_end" in event_types
            and "agent_settled" in event_types
            and "bash" in tool_starts
            and "read" in tool_starts
            and len(tool_ends) >= 2
            and all(e.get("isError") is False for e in tool_ends),
            f"types={event_types} starts={tool_starts}",
        )
        check(
            "RPC 실시간 steer: 실행 중 전송한 steer 명령(id=req-06-steer)이 queued 응답 및 다음 LLM 턴에 전달됨",
            steer_sent
            and steer_response is not None
            and steer_response.get("success") is True
            and steer_response.get("data", {}).get("disposition") == "queued"
            and "STEER-CHECK-BILLING-SLA" in llm.all_text(),
            f"steer_sent={steer_sent} steer_res={steer_response}",
        )
        check(
            "RPC bash 컨텍스트 연계: 이전 RPC bash 출력(RPC-BASH-LINE-1)이 다음 prompt의 LLM 요청 메시지에 자동 포함됨",
            "RPC-BASH-LINE-1" in llm.all_text() and "billing-api" in llm.all_text(),
            llm.all_text()[:600],
        )

        # 6. get_messages: 누적 대화 메시지 검증
        res_msgs, _ = client.call("req-07-msgs", "get_messages")
        msgs = res_msgs.get("data", {}).get("messages", [])
        roles = [m.get("role") for m in msgs]
        msgs_blob = json.dumps(msgs, ensure_ascii=False)
        check(
            "RPC get_messages: bashExecution·user·assistant·toolResult·steer·최종 응답이 모두 기록됨",
            res_msgs.get("id") == "req-07-msgs"
            and res_msgs.get("success") is True
            and "user" in roles
            and "assistant" in roles
            and "toolResult" in roles
            and "STEER-CHECK-BILLING-SLA" in msgs_blob
            and "RPC-MULTI-TURN-COMPLETE" in msgs_blob,
            f"roles={roles} count={len(msgs)}",
        )

        # 7. new_session: 세션 초기화 및 상태 리셋 검증
        res_new, _ = client.call("req-08-new", "new_session")
        res_state_reset, _ = client.call("req-09-state", "get_state")
        reset_data = res_state_reset.get("data", {})
        check(
            "RPC new_session: cancelled=false 및 후속 get_state에서 messageCount=0·새 sessionId 확인",
            res_new.get("id") == "req-08-new"
            and res_new.get("success") is True
            and res_new.get("data", {}).get("cancelled") is False
            and reset_data.get("messageCount") == 0
            and reset_data.get("sessionId") != initial_sid,
            f"res_new={res_new} reset_data={reset_data}",
        )

        # 8. Clean EOF shutdown
        rc = client.close_and_wait(timeout=15.0)
        check(
            "RPC 정상 종료: stdin EOF 전송 후 깔끔하게 exit code 0으로 종료",
            rc == 0,
            f"rc={rc} stderr={''.join(client.stderr_chunks)[-400:]}",
        )
    finally:
        if client.proc.poll() is None:
            client.proc.kill()
            client.proc.wait(timeout=5)

finish()
