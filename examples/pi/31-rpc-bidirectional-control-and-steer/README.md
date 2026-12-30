# PI-31: `pi --mode rpc` 양방향 제어 프로토콜 — `id` 상관관계·직접 `bash`·실시간 `steer`·세션 리셋

- **난이도**: ★★★ · **모델**: 불필요(`FakeLLM` 자동 검증) · **기준**: `pi 1.11.0`

## 목적

[PI-10](../10-rpc-and-combined/)이 단발 stdin 파이프로 `get_state`와 `get_commands`만 조회했다면, **PI-31**은 실제 IDE·웹 UI·오케스트레이터가 장기 실행 `pi --mode rpc` 프로세스를 **양방향(bidirectional)**으로 구동하는 전체 제어 루프를 Python `subprocess.Popen` 클라이언트로 구현·검증합니다.

검증하는 전체 RPC 명령 및 스트림 수명주기:
1. **`get_state`**: 초기 세션 상태·모델(`fake/echo`)·`sessionId` 조회
2. **`get_available_models`**: 등록된 모델 카탈로그 조회(`echo`, `fast`)
3. **`set_thinking_level`**: `reasoning: true` 모델에서 사고 강도를 `high`로 전환 후 `get_state` 반영 확인
4. **`bash`**: 에이전트 루프를 거치지 않는 RPC 직접 셸 실행 + 동일 `id`가 붙은 `bash_execution_update` 스트리밍 수신 + 다음 `prompt` 컨텍스트 자동 연계 검증
5. **`prompt` + 실시간 `steer`**: `disposition: "started"` 즉시 응답 후 `tool_execution_start` 시점에 동적으로 `steer`를 주입(`disposition: "queued"`)하여 다음 LLM 턴에 반영하고 `agent_start` → `tool_execution_start/end` → `agent_end` → `agent_settled` 완주
6. **`get_messages`**: 누적된 `bashExecution`·`user`·`assistant`·`toolResult`·`steer` 메시지 검증
7. **`new_session`**: 프로세스를 재시작하지 않고 세션 초기화(`cancelled: false`, `messageCount: 0`, 새 `sessionId`)
8. **정상 종료(Clean EOF Shutdown)**: `stdin.close()`만으로 보류 작업 정리 후 `exit code 0` 종료

## 프로토콜 흐름

```text
Client (Python Popen)                         pi --mode rpc
  │                                                │
  ├─ {"id":"req-01-state","type":"get_state"} ────▶│
  │◀─ {"id":"req-01-state","type":"response",...} ─┤
  │                                                │
  ├─ {"id":"req-04-bash","type":"bash",...} ──────▶│
  │◀─ {"type":"bash_execution_update","id":"req-04-bash",...}
  │◀─ {"id":"req-04-bash","type":"response",...} ──┤
  │                                                │
  ├─ {"id":"req-05-prompt","type":"prompt",...} ──▶│
  │◀─ {"id":"req-05-prompt","type":"response","data":{"disposition":"started"}}
  │◀─ {"type":"agent_start"} ──────────────────────┤
  │◀─ {"type":"tool_execution_start","toolName":"bash",...}
  ├─ {"id":"req-06-steer","type":"steer",...} ────▶│  ◀─ 실행 중 실시간 방향 전환!
  │◀─ {"id":"req-06-steer","type":"response","data":{"disposition":"queued"}}
  │◀─ {"type":"tool_execution_end",...} ───────────┤
  │◀─ {"type":"tool_execution_start","toolName":"read",...}
  │◀─ {"type":"tool_execution_end",...} ───────────┤
  │◀─ {"type":"agent_end",...} ────────────────────┤
  │◀─ {"type":"agent_settled","aborted":false} ────┤  ◀─ 완전 유휴 시그널
  │                                                │
  ├─ {"id":"req-08-new","type":"new_session"} ────▶│
  ├─ stdin EOF ───────────────────────────────────▶│ (exit 0)
```

## 파일 구성

```text
31-rpc-bidirectional-control-and-steer/
├── README.md
├── service.yaml     # 멀티턴 read 도구 호출 대상 픽스처
└── check.py         # PiRpcClient + 11개 양방향 RPC 검증 항목
```

## 실행 방법

```bash
cd examples/pi/31-rpc-bidirectional-control-and-steer
python3 check.py
```

## 실전 함정 및 주의사항 (`pi 1.11.0`)

1. **엄격한 LF(`\n`) 프레이밍**:
   `docs/rpc.md`가 강조하듯 JSON 문자열 안에 유효하게 들어갈 수 있는 Unicode 줄 구분자(`U+2028`, `U+2029`) 때문에 일반 텍스트 줄 리더 대신 바이너리 파이프(`bufsize=0`, `stdout.readline()`)로 LF만 분리해 UTF-8 디코딩해야 안전합니다.
2. **`agent_end`가 아니라 `agent_settled`를 완료 경계로 대기하세요**:
   `agent_end`는 단일 저수준 에이전트 실행의 끝을 알릴 뿐이며, 자동 재시도·컴팩션 복구·큐에 쌓인 `steer`/`follow_up`이 있으면 실행이 계속 이어집니다. 클라이언트가 완전 유휴 상태를 기다릴 때는 반드시 `agent_settled`를 기준으로 삼아야 합니다.
3. **`bash` 명령의 컨텍스트 전달 시점**:
   RPC `bash` 명령은 즉시 실행되고 `bash_execution_update` 스트림(동일 `id` 반복)과 최종 응답을 돌려주지만, LLM에는 즉시 요청을 보내지 않고 **다음 `prompt`가 도착할 때** `UserMessage`로 변환해 컨텍스트에 포함합니다(`excludeFromContext: true`로 생략 가능).
4. **비동기 `id` 상관관계**:
   실행 중에 `steer`·`get_state` 등을 보내면 세션 이벤트(`tool_execution_*`, `message_update`, `queue_update`)와 명령 `response`가 인터리빙되므로 응답 순서가 아니라 `type === "response" && id === reqId`로 매칭해야 합니다.
5. **`set_thinking_level`과 모델의 `reasoning` 속성**:
   `models.json`의 모델 정의에 `"reasoning": true`가 설정되어 있어야 `high` 같은 사고 레벨이 유지됩니다(미지원 모델은 `"off"`로 클램프됨).
