# OMP-29: `omp --mode rpc` 양방향 프로토콜 & 헤드리스 자동화 (`--no-ui`)

- **난이도**: ★★★ · **모델**: 불필요 (`FakeLLM` 자동 검증) · **기준**: `omp/19.8.11`

## 목적

IDE·웹 UI·오케스트레이터가 장기 실행 `omp --mode rpc` 자식 프로세스를 stdin/stdout JSONL로 제어하는 전체 프로토콜 수명주기를 Python `OmpRpcClient`(`rpc_client.py`)로 구현·검증합니다.

1. **시작 핸드셰이크 (`ready` + `available_commands_update`)**:
   - 프로세스 기동 직후 `omp`가 발행하는 `ready` 프레임(`protocolVersion: 1`, `supportedProtocolVersions: [1, 2]`, `maxFrameBytes`, `supportsBashExcludeFromContext: true`)을 확인합니다.
   - 이어서 푸시되는 `available_commands_update` 프레임에 내장 슬래시 명령과 확장(`.omp/extensions/rpc-probe.ts`)이 등록한 커스텀 명령(`rpc-status`)이 포함되는지 확인합니다.
2. **`id` 상관 요청-응답 (`get_state`, `bash`, `prompt`, `get_messages`, `new_session`)**:
   - 모든 요청에 고유 `id`를 부여하고, 비동기 이벤트와 인터리빙되는 stdout 스트림에서 `type === "response" && id === reqId`로 응답을 매칭합니다.
3. **`bash` 직접 실행 & `excludeFromContext` 경계**:
   - 에이전트 턴 없이 RPC로 직접 셸 명령을 실행하되, 기본 호출(`OMP_RPC_INCLUDED_29`)은 다음 `prompt`의 모델 컨텍스트에 포함되고 `excludeFromContext: true` 호출(`OMP_RPC_EXCLUDED_29`)은 모델 요청에서 완전히 제외됨을 `FakeLLM`으로 증명합니다.
4. **멀티턴 `prompt` 이벤트 스트림 & `session_settled`**:
   - `agent_start` → `turn_start` → `tool_execution_start/end`(`read service.yaml`) → `turn_end` → `agent_end` → `prompt_result` → `session_settled` 전체 수명주기를 완주합니다.
5. **무재시작 세션 리셋(`new_session`) & Clean EOF 종료**:
   - 프로세스를 유지한 채 `new_session`으로 새 `sessionId`와 `messageCount: 0`을 얻고, `stdin.close()`만으로 `exit code 0` 정상 종료합니다.
6. **`--mode rpc` vs `--mode rpc --no-ui` 헤드리스 확장 모드**:
   - 기본 `--mode rpc`에서는 확장 `ctx.hasUI === true`로 RPC UI 다이얼로그 요청이 허용되는 반면, `--mode rpc --no-ui`에서는 `ctx.mode === "rpc"`, `ctx.hasUI === false`로 완전 헤드리스 자동화 모드가 활성화됨을 비교 검증합니다.

## 프로토콜 시퀀스

```text
OmpRpcClient (Python Popen, binary LF framing)         omp --mode rpc
  │                                                         │
  │◀─ {"type":"ready","protocolVersion":1,                  │
  │    "supportedProtocolVersions":[1,2],                   │
  │    "supportsBashExcludeFromContext":true,...}           │
  │◀─ {"type":"available_commands_update","commands":[...]} │
  │                                                         │
  ├─ {"id":"req-state-1","type":"get_state"} ──────────────▶│
  │◀─ {"id":"req-state-1","type":"response",...} ───────────┤
  │                                                         │
  ├─ {"id":"req-bash-inc","type":"bash","command":...} ────▶│  (다음 prompt 컨텍스트 포함)
  ├─ {"id":"req-bash-exc","type":"bash",                    │
  │   "command":...,"excludeFromContext":true} ────────────▶│  (모델 컨텍스트 제외)
  │                                                         │
  ├─ {"id":"req-prompt-1","type":"prompt","message":...} ──▶│
  │◀─ {"id":"req-prompt-1","type":"response","success":true}│
  │◀─ agent_start -> tool_execution_start/end -> agent_end  │
  │◀─ prompt_result -> session_settled                      │  ◀─ 완료 경계!
  │                                                         │
  ├─ {"id":"req-msgs-1","type":"get_messages"} ────────────▶│
  ├─ {"id":"req-new-1","type":"new_session"} ──────────────▶│  (새 sessionId, count=0)
  ├─ stdin EOF ────────────────────────────────────────────▶│  (exit 0)
```

## 파일 구성

```text
29-rpc-mode-protocol-and-automation/
├── README.md
├── rpc_client.py                    # 재사용 가능한 OmpRpcClient (엄격 LF 프레이밍 + id 상관)
├── check.py                         # 11개 양방향 RPC & --no-ui 자동 검증
├── service.yaml                     # 멀티턴 read 도구 호출 대상 픽스처
└── .omp/
    └── extensions/
        └── rpc-probe.ts             # rpc-status 명령 등록 & ctx.mode / ctx.hasUI 기록
```

## 실행 방법

```bash
cd examples/omp/29-rpc-mode-protocol-and-automation
python3 check.py
```

## `omp/19.8.11` RPC 실전 주의사항 (Pi와의 차이 포함)

1. **완료 시그널 이름**: Pi가 `agent_settled`를 보내는 반면, `omp/19.8.11`은 `prompt_result` 직후 `session_settled`를 발행합니다.
2. **시작 프레임**: 요청을 보내기 전에 서버가 `ready`와 `available_commands_update`를 선제 푸시합니다. 특히 `excludeFromContext`를 쓰기 전에 `ready.supportsBashExcludeFromContext === true`를 확인하는 것이 권장 규약입니다.
3. **엄격한 LF(`\n`) 프레이밍**: JSON 문자열 안에 유효하게 포함될 수 있는 Unicode 줄 구분자(`U+2028`, `U+2029`) 때문에 텍스트 모드 `readline()` 대신 바이너리 파이프(`bufsize=0`)로 `\n`만 분리해 UTF-8 디코딩해야 프로토콜 깨짐을 방지할 수 있습니다.
4. **CI/봇 자동화에서는 `--no-ui` 권장**: 확장이 `ctx.ui.confirm()` 등을 띄워 RPC 클라이언트를 대기 상태로 막는 사고를 방지하려면 `--mode rpc --no-ui`로 `ctx.hasUI = false`를 강제하세요.
