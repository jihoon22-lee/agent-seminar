# PI-32: Minimal Core 철학 실전 — TypeScript 확장으로 만드는 DIY 병렬 서브에이전트 워커 풀

- **난이도**: ★★★ · **모델**: 불필요(`RoutingFakeLLM` 자동 검증) · **기준**: `pi 1.11.0`

## 목적

Pi는 OpenCode나 Claude Code와 달리 **내장 서브에이전트 기능을 의도적으로 코어에 포함하지 않습니다(Minimal Core 철학)**. 대신 팀이 원하는 격리 정책·동시성·결과 집계 포맷에 맞춰 **확장(`pi.registerTool`) + 헤드리스 `pi -p --mode json` 프로세스**로 직접 서브에이전트 오케스트레이터를 조립하도록 설계되어 있습니다.

이 예제는 약 160줄의 단일 확장 파일(`.pi/extensions/subagent-pool.ts`)로 프로덕션 수준의 **읽기 전용 병렬 워커 풀(`delegate_workers`)**을 직접 구현하고 검증합니다.

## 아키텍처

```text
Parent Pi Session (--approve, default tools + delegate_workers)
  │
  └─ tool_call: delegate_workers({ tasks: [security-auditor, perf-reviewer] })
        │
        ├─ Promise.all (node:child_process spawn)
        │    ├─ Worker 1: pi -p --mode json --no-session --offline --no-approve
        │    │            --tools read,grep,find,ls  (src/auth.py 분석)
        │    │
        │    └─ Worker 2: pi -p --mode json --no-session --offline --no-approve
        │                 --tools read,grep,find,ls  (src/worker.py 분석)
        │
        └─ 각 워커 JSONL stdout 파싱 (tool_execution_end / message_end)
           -> 병합된 구조화 JSON 리포트를 부모 에이전트의 다음 턴으로 반환
```

## 핵심 격리 설계 3가지

1. **도구 격리 (`--tools read,grep,find,ls`)**:
   자식 워커는 `bash`, `write`, `edit` 없이 오직 4개의 읽기 전용 도구만 보유합니다. 분석 워커가 의도치 않게 파일을 수정하거나 임의 명령을 실행할 수 없습니다.
2. **신뢰·재귀 차단 (`--no-approve`)**:
   자식 워커는 프로젝트 로컬 `.pi/extensions/subagent-pool.ts`를 다시 로드하지 않으므로 `delegate_workers`가 자식에게 노출되지 않으며 **무한 재귀 위임이 원천 차단**됩니다.
3. **세션 오염 방지 (`--no-session --offline`) + 에이전트 디렉터리·모델 승계 (`--agent-dir`, `--model`)**:
   부모의 `getAgentDir()`과 현재 `ctx.model`을 그대로 승계해 동일한 프로바이더/모델 구성을 쓰면서도 임시 워커 세션 파일은 디스크에 남기지 않습니다.

## 파일 구성

```text
32-diy-subagent-worker-pool/
├── README.md
├── check.py                              # RoutingFakeLLM 병렬 라우팅 + 9개 격리·집계 검증
├── .pi/
│   └── extensions/
│       └── subagent-pool.ts              # delegate_workers 커스텀 도구 (TypeBox + Promise.all)
└── src/
    ├── auth.py                           # security-auditor 대상 (하드코딩 DEBUG_ADMIN_TOKEN)
    └── worker.py                         # perf-reviewer 대상 (N+1 조회 + 무한 재시도)
```

## 실행 방법

```bash
cd examples/pi/32-diy-subagent-worker-pool
python3 check.py
```

실제 LLM 모델로 직접 시험해 보려면:

```bash
cd examples/pi/32-diy-subagent-worker-pool
pi --approve -p "delegate_workers로 security-auditor와 perf-reviewer 워커를 병렬 실행해 src/를 분석해 줘"
```

## 실전 함정 및 주의사항 (`pi 1.11.0`)

1. **Bun 컴파일 바이너리에서의 자기 호출(`getPiInvocation`)**:
   `pi 1.11.0`은 Bun 단일 바이너리로 패키징되어 있어 `process.argv[1]`이 가상 경로(`/$bunfs/root/...`)를 가리킬 수 있습니다. 자식 프로세스를 띄울 때 `process.argv[1]`을 그대로 인자로 넘기면 실패하므로, 가상 경로 여부를 확인해 `process.execPath`를 직접 호출해야 합니다(Pi 공식 `subagent` 확장과 동일한 패턴).
2. **병렬 자식 워커와 결정론적 테스트(`RoutingFakeLLM`)**:
   `Promise.all`로 2개의 자식 워커가 동시에 기동하면 HTTP 요청 도착 순서가 비결정적이 됩니다. `check.py`는 `FakeLLM`을 확장한 `RoutingFakeLLM`으로 도구 목록(`delegate_workers` 보유 여부)과 역할 태그(`security-auditor` / `perf-reviewer`)를 기준으로 요청을 락(lock) 하에 역할별 큐로 분배해 100% 결정적 검증을 달성합니다.
3. **자식 프로세스 취소 전파(`AbortSignal`)**:
   부모 `execute(..., signal)`에 전달된 `AbortSignal`을 각 자식 프로세스의 `SIGTERM` 핸들러에 연결해야 부모가 중단(Esc/abort)될 때 고아(orphan) 워커 프로세스가 남지 않습니다.
