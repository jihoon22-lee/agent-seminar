"""재사용 가능한 `omp --mode rpc` 양방향 제어 클라이언트 (Python 표준 라이브러리 전용).

핵심 설계:
- Unicode 줄 구분자(U+2028/U+2029)로 인한 잘못된 줄 분할을 피하기 위해
  바이너리 파이프(`bufsize=0`, `stdout.readline()`)로 엄격한 LF(`\n`) 프레이밍만 수행합니다.
- 모든 명령에 고유 `id`를 부여하고, 비동기 세션 이벤트와 인터리빙되는 출력 스트림에서
  `type == "response" and id == req_id`로 정확히 응답을 상관(correlate)합니다.
- 시작 시 `ready` 핸드셰이크와 `available_commands_update` 프레임을 수집하고,
  턴 완료 경계로는 `session_settled`를 대기합니다.
"""
from __future__ import annotations

import json
import queue
import subprocess
import threading
import time
from pathlib import Path
from typing import Any


class OmpRpcClient:
    def __init__(
        self,
        cmd: list[str],
        cwd: Path | str,
        env: dict[str, str],
    ) -> None:
        self.cmd = cmd
        self.proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        self._queue: queue.Queue[dict[str, Any] | None] = queue.Queue()
        self._stderr_chunks: list[bytes] = []
        self._req_counter = 0
        self.all_frames: list[dict[str, Any]] = []
        self._reader = threading.Thread(target=self._read_stdout, daemon=True)
        self._err_reader = threading.Thread(target=self._read_stderr, daemon=True)
        self._reader.start()
        self._err_reader.start()

    def _read_stdout(self) -> None:
        assert self.proc.stdout is not None
        while True:
            raw_line = self.proc.stdout.readline()
            if not raw_line:
                self._queue.put(None)
                break
            text = raw_line.decode("utf-8", errors="replace").strip()
            if not text.startswith("{"):
                continue
            try:
                frame = json.loads(text)
            except json.JSONDecodeError:
                continue
            self.all_frames.append(frame)
            self._queue.put(frame)

    def _read_stderr(self) -> None:
        assert self.proc.stderr is not None
        while True:
            chunk = self.proc.stderr.read(4096)
            if not chunk:
                break
            self._stderr_chunks.append(chunk)

    @property
    def stderr_text(self) -> str:
        return b"".join(self._stderr_chunks).decode("utf-8", errors="replace")

    def _next_id(self, prefix: str) -> str:
        self._req_counter += 1
        return f"{prefix}-{self._req_counter:02d}"

    def send_raw(self, payload: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        wire = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
        self.proc.stdin.write(wire)
        self.proc.stdin.flush()

    def wait_startup(self, timeout: float = 20.0) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """`ready`와 이어지는 `available_commands_update` 프레임을 수집합니다."""
        ready_frame: dict[str, Any] | None = None
        commands_frame: dict[str, Any] | None = None
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            # ready를 이미 받았다면 available_commands_update는 짧은 grace window만 대기
            wait_sec = 0.6 if ready_frame is not None else max(0.1, deadline - time.monotonic())
            try:
                frame = self._queue.get(timeout=wait_sec)
            except queue.Empty:
                if ready_frame is not None:
                    break
                continue
            if frame is None:
                break
            ftype = frame.get("type")
            if ftype == "ready":
                ready_frame = frame
            elif ftype == "available_commands_update":
                commands_frame = frame
                if ready_frame is not None:
                    break
        return ready_frame, commands_frame

    def request(
        self,
        command_type: str,
        *,
        req_id: str | None = None,
        timeout: float = 20.0,
        **params: Any,
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        """명령을 전송하고 동일한 `id`의 `response` 프레임과 중간 이벤트를 반환합니다."""
        rid = req_id or self._next_id(command_type)
        self.send_raw({"id": rid, "type": command_type, **params})

        events: list[dict[str, Any]] = []
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                frame = self._queue.get(timeout=max(0.1, deadline - time.monotonic()))
            except queue.Empty:
                break
            if frame is None:
                break
            if frame.get("type") == "response" and frame.get("id") == rid:
                return frame, events
            events.append(frame)
        return None, events

    def prompt_and_wait(
        self,
        message: str,
        *,
        req_id: str | None = None,
        timeout: float = 25.0,
    ) -> tuple[dict[str, Any] | None, list[dict[str, Any]], dict[str, Any] | None]:
        """`prompt` 명령을 보내고 응답 수신 후 `session_settled`까지 모든 이벤트를 수집합니다."""
        resp, pre_events = self.request("prompt", req_id=req_id, timeout=timeout, message=message)
        events = list(pre_events)
        settled: dict[str, Any] | None = next(
            (e for e in events if e.get("type") == "session_settled"),
            None,
        )
        deadline = time.monotonic() + timeout
        while settled is None and time.monotonic() < deadline:
            try:
                frame = self._queue.get(timeout=max(0.1, deadline - time.monotonic()))
            except queue.Empty:
                break
            if frame is None:
                break
            events.append(frame)
            if frame.get("type") == "session_settled":
                settled = frame
                break
        return resp, events, settled

    def close(self, timeout: float = 10.0) -> int:
        """표준 입력 EOF로 정상 종료를 요청하고 종료 코드를 반환합니다."""
        if self.proc.stdin and not self.proc.stdin.closed:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        try:
            return self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            return self.proc.wait(timeout=5)
