# 5. 양방향 RPC 자동화, DIY 서브에이전트, 캡스톤과 문제 해결

이 문서는 Pi(`1.11.0`)를 IDE·웹 UI·CI/CD 파이프라인·사내 자동화 백엔드에 통합하는 **양방향 `--mode rpc` JSONL 프로토콜**, RPC Extension UI 왕복, Minimal Core 철학의 정수인 **DIY 병렬 서브에이전트 워커 풀(`PI-32`)**, 3방식 비교와 **7계층 프로덕션 장애 대응 캡스톤(`PI-34`)**, TypeScript SDK 임베딩 개요, 그리고 34개 예제를 검증하며 확인한 **전체 트러블슈팅 사전**을 제공합니다.
모든 프로토콜 프레임과 함정은 실제 **pi 1.11.0** 바이너리에서 직접 검증했습니다.

관련 예제: [PI-10 RPC 기본·통합](../../../examples/pi/10-rpc-and-combined/) · [PI-29 RPC Extension UI 왕복](../../../examples/pi/29-tui-themes-keybindings-and-rpc-ui/) · [PI-31 양방향 RPC·`steer`](../../../examples/pi/31-rpc-bidirectional-control-and-steer/) · [PI-32 DIY 병렬 서브에이전트 워커 풀](../../../examples/pi/32-diy-subagent-worker-pool/) · [PI-33 3방식 비교](../../../examples/pi/33-combined-three-ways-comparison/) · [PI-34 7계층 프로덕션 캡스톤](../../../examples/pi/34-combined-incident-and-ci-platform/)

---

## 양방향 `--mode rpc` JSONL 제어 프로토콜 (`PI-10` · `PI-31`)

단발성 CI 출력에는 `pi -p --mode json`으로 충분하지만, IDE 플러그인·웹 프런트엔드·장기 실행 오케스트레이터는 **`pi --mode rpc`**로 하나의 장기 실행 프로세스를 띄워 stdin/stdout JSONL로 양방향 제어합니다.

### 전체 프로토콜 시퀀스 (`PI-31` 실증)

```text
  Host App (Python Popen / Node / Go)                 pi --mode rpc --approve
     │                                                        │
     ├─ {"id":"r1","type":"get_state"} ──────────────────────▶│
     │◀─ {"id":"r1","type":"response","data":{sessionId,...}}─┤
     ├─ {"id":"r2","type":"get_available_models"} ───────────▶│
     ├─ {"id":"r3","type":"set_thinking_level","level":"high"}▶│ (reasoning: true 모델 필수!)
     ├─ {"id":"r4","type":"bash","command":"uname -s"} ──────▶│
     │◀─ {"type":"bash_execution_update","id":"r4",...} ──────┤ (스트리밍 chunk)
     │◀─ {"id":"r4","type":"response","data":{output,...}} ───┤ (다음 prompt에 자동 컨텍스트 연계)
     │                                                        │
     ├─ {"id":"r5","type":"prompt","message":"분석 시작"} ───▶│
     │◀─ {"id":"r5","type":"response","data":{"disposition":"started"}}
     │◀─ {"type":"agent_start"} ──────────────────────────────┤
     │◀─ {"type":"tool_execution_start","toolName":"bash"} ───┤
     ├─ {"id":"r6","type":"steer","message":"service.yaml도!"}▶│ ◀─ 실행 중 실시간 방향 전환!
     │◀─ {"id":"r6","type":"response","data":{"disposition":"queued"}}
     │◀─ {"type":"tool_execution_end",...} ───────────────────┤
     │◀─ {"type":"agent_end"} ────────────────────────────────┤ (단일 루프 끝)
     │◀─ {"type":"agent_settled","aborted":false} ────────────┤ ◀─ ★ 완전 유휴 경계 시그널!
     │                                                        │
     ├─ {"id":"r7","type":"get_messages"} ───────────────────▶│ (누적 메시지 전체 검증)
     ├─ {"id":"r8","type":"compact","customInstructions":"..."}▶│ (세션 압축 트리거)
     ├─ {"id":"r9","type":"new_session"} ────────────────────▶│ (프로세스 재시작 없이 세션 리셋)
     └─ stdin EOF (close) ───────────────────────────────────▶│ (보류 작업 정리 후 exit 0)
```

### 주요 RPC 명령 요약

| 명령 `type` | 핵심 필드 | 동작 및 주의점 |
|---|---|---|
| `get_state` | `id` | 현재 `sessionId`, `model`, `thinkingLevel`, `isStreaming`, `messageCount` 조회 |
| `get_commands` | `id` | 등록된 슬래시 명령(프롬프트 템플릿·스킬·확장 명령) 목록 조회 |
| `get_available_models` | `id` | 현재 사용 가능한 물리·가상 모델 카탈로그 조회 |
| `set_thinking_level` | `id`, `level` | 사고 레벨 전환. **`models.json`에 `"reasoning": true`가 없으면 `"off"`로 클램프됨** |
| `bash` | `id`, `command`, `excludeFromContext?` | 에이전트 루프 없이 직접 셸 실행 + 동일 `id`로 `bash_execution_update` 스트리밍. 기본적으로 다음 `prompt`의 컨텍스트에 자동 포함됨(`excludeFromContext: true`로 제외 가능) |
| `prompt` | `id`, `message` | 새 사용자 프롬프트 실행 (`disposition: "started"` 즉시 응답 후 이벤트 스트리밍) |
| `steer` / `follow_up` | `id`, `message` | 실행 중 긴급 방향 전환(`steer`, 현재 도구 직후 주입) 또는 턴 완료 후 후속 지시(`follow_up`) 큐잉 (`disposition: "queued"`) |
| `abort` | `id` | 진행 중인 에이전트 실행 중단 |
| `get_messages` | `id` | 현재 세션의 `bashExecution`·`user`·`assistant`·`toolResult` 메시지 배열 조회 |
| `compact` | `id`, `customInstructions?` | 세션 압축 실행 (`session_before_compact` 훅 발화) |
| `new_session` | `id` | 프로세스 재기동 없이 새 `sessionId`로 초기화 (`messageCount: 0`) |

### 프로덕션 RPC 클라이언트 4대 필수 규약 (`PI-31`)

1. **엄격한 LF(`\n`) 바이너리 프레이밍**: JSON 문자열 내부에 유효하게 포함될 수 있는 Unicode 줄 구분자(`U+2028`, `U+2029`) 때문에 텍스트 모드 줄 리더 대신 **바이너리 파이프(`bufsize=0`, `stdout.readline()`)**로 오직 `\n` 기준으로만 프레임을 분리해 UTF-8 디코딩해야 파싱 깨짐이 없습니다.
2. **`agent_end`가 아니라 `agent_settled`를 완료 경계로 대기**: `agent_end`는 단일 저수준 에이전트 실행 종료일 뿐이며, 자동 재시도·컴팩션 복구·큐에 쌓인 `steer`/`follow_up`이 있으면 실행이 계속 이어집니다. 클라이언트가 완전 유휴 상태를 기다릴 때는 반드시 **`type === "agent_settled"`**를 기준으로 삼으세요.
3. **순서가 아닌 `id` 상관관계 매칭**: `prompt` 실행 도중 `steer`·`get_state`를 보내면 비동기 이벤트(`tool_execution_*`, `message_update`, `queue_update`)와 명령 `response`가 인터리빙됩니다. 항상 `frame.type === "response" && frame.id === reqId`로 응답을 매칭하세요.
4. **Clean EOF Shutdown**: 별도 종료 명령을 억지로 만들거나 `SIGKILL`로 죽이지 말고 `proc.stdin.close()`만 호출하면 Pi가 진행 중인 정리 작업을 마치고 `exit code 0`으로 깔끔하게 종료합니다.

### 프로덕션 Python 양방향 RPC 클라이언트 최소 구현 (`PI-31` 패턴)

```python
import json, subprocess

class PiRpcClient:
    def __init__(self, args: list[str], cwd: str):
        # ★ bufsize=0 바이너리 파이프: U+2028/U+2029가 JSON 문자열 안에 있어도 오직 LF(\n)로만 분리!
        self.proc = subprocess.Popen(
            ["pi", "--mode", "rpc", *args],
            cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0,
        )
        self.events: list[dict] = []

    def send(self, payload: dict) -> None:
        self.proc.stdin.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
        self.proc.stdin.flush()

    def recv(self) -> dict:
        line = self.proc.stdout.readline()
        if not line:
            raise EOFError("pi rpc stdout closed")
        return json.loads(line.decode("utf-8"))

    def call(self, req_id: str, cmd_type: str, **kwargs) -> dict:
        self.send({"id": req_id, "type": cmd_type, **kwargs})
        while True:
            frame = self.recv()
            if frame.get("type") == "response" and frame.get("id") == req_id:
                return frame
            self.events.append(frame)  # 인터리빙된 비동기 세션 이벤트 보관

    def wait_settled(self, on_event=None) -> dict:
        while True:
            frame = self.recv()
            self.events.append(frame)
            if on_event:
                on_event(frame)  # 예: tool_execution_start 시점에 steer 주입!
            if frame.get("type") == "agent_settled":
                return frame

    def close(self) -> int:
        self.proc.stdin.close()
        return self.proc.wait(timeout=15)
```

---

## RPC Extension UI 왕복 프로토콜 (`PI-29`)

Extension이 `ctx.ui.confirm()`, `ctx.ui.select()`, `ctx.ui.notify()`, `ctx.ui.setStatus()`, `ctx.ui.setWidget()`을 호출하면, TUI에서는 터미널 다이얼로그가 뜨지만 **`--mode rpc`에서는 stdout으로 `extension_ui_request` JSONL 프레임이 송출**됩니다([PI-29](../../../examples/pi/29-tui-themes-keybindings-and-rpc-ui/)).

```jsonc
// 1) Pi → Host App (블로킹 다이얼로그 요청)
{"type":"extension_ui_request","id":"ui-1","method":"confirm","title":"프로덕션 배포 승인","message":"billing@2.1.0 배포를 승인하시겠습니까?"}

// 2) Host App → Pi (클라이언트가 stdin으로 응답을 돌려줄 때까지 Extension의 await이 대기)
{"type":"extension_ui_response","id":"ui-1","confirmed":true}

// 3) Pi → Host App (선택지 요청)
{"type":"extension_ui_request","id":"ui-2","method":"select","title":"배포 전략","options":["canary","blue-green","rolling"]}

// 4) Host App → Pi
{"type":"extension_ui_response","id":"ui-2","value":"canary"}

// 5) Pi → Host App (비블로킹 fire-and-forget — 응답 불필요!)
{"type":"extension_ui_request","id":"ui-3","method":"setWidget","widgetKey":"deploy-status","widgetLines":["billing@2.1.0 -> canary"]}
```

이 설계 덕분에 **단 하나의 Extension 코드**가 대화형 터미널 TUI, VS Code/IDE 패널, 사내 웹 대시보드 승인 모달 어디서든 수정 없이 그대로 동작합니다.

---

## DIY 병렬 서브에이전트 워커 풀 (`PI-32`)

Pi 코어에는 내장 서브에이전트가 없습니다. 대신 [PI-32](../../../examples/pi/32-diy-subagent-worker-pool/)처럼 약 160줄의 Extension(`.pi/extensions/subagent-pool.ts`)으로 팀의 격리 규칙과 출력 스키마에 딱 맞는 **`delegate_workers`** 병렬 워커 풀을 직접 조립합니다.

### 3중 안전 격리 + Bun 가상 경로 자기 호출 방어

```ts
// PI-32 핵심 발췌: Bun 단일 바이너리(/$bunfs/root/...) 안전한 자기 호출 헬퍼
function getPiInvocation(args: string[]): { command: string; args: string[] } {
  const currentScript = process.argv[1];
  const isBunVirtualScript =
    currentScript !== undefined &&
    (currentScript.startsWith("/$bunfs/root/") || /^[A-Za-z]:[\\/]~BUN[\\/]root[\\/]/.test(currentScript));
  if (currentScript && !isBunVirtualScript && fs.existsSync(currentScript)) {
    return { command: process.execPath, args: [currentScript, ...args] };
  }
  const execName = path.basename(process.execPath).toLowerCase();
  if (!/^(node|bun)(\.exe)?$/.test(execName)) {
    return { command: process.execPath, args };
  }
  return { command: "pi", args };
}
```

각 워커는 `Promise.all`로 병렬 실행되며 다음 플래그로 완벽히 격리됩니다:
- `--tools read,grep,find,ls` — 읽기 전용 4도구만 허용(`bash`/`write`/`edit` 제거)
- `--no-approve` — `.pi/extensions/subagent-pool.ts` 재로드 차단 → **무한 재귀 위임 원천 봉쇄**
- `--no-session --offline` — 임시 워커 세션 디스크 오염 방지
- `--agent-dir <getAgentDir()> --model <ctx.model>` — 부모의 프로바이더·모델 설정 그대로 승계
- `-p --mode json` — 워커 stdout JSONL(`tool_execution_end`, `message_end`)을 파싱해 구조화 JSON 리포트로 집계
- `signal.addEventListener("abort", () => child.kill("SIGTERM"))` — 부모 중단 시 고아(orphan) 자식 프로세스 즉시 정리

```text
  Parent Pi (--approve, default tools + delegate_workers)
    └─ delegate_workers({ tasks: [security-auditor, perf-reviewer] })
         ├─ Promise.all ──┬─ Worker 1: pi -p --mode json --no-session --offline --no-approve
         │                │            --tools read,grep,find,ls  (src/auth.py 감사)
         │                └─ Worker 2: pi -p --mode json --no-session --offline --no-approve
         │                             --tools read,grep,find,ls  (src/worker.py 감사)
         └─ JSONL stdout 파싱 → { workers: [{ role, status, turns, toolsUsed, finding }] } 반환
```

> **병렬 워커 자동 테스트 팁 (`PI-32`)**: `Promise.all`로 두 자식 워커가 동시에 LLM을 호출하면 HTTP 요청 도착 순서가 비결정적이 됩니다. [PI-32](../../../examples/pi/32-diy-subagent-worker-pool/)의 `check.py`처럼 `FakeLLM`을 상속해 요청 본문의 도구 목록(`delegate_workers` 보유 여부)과 시스템 프롬프트 역할 태그(`[WORKER-ROLE:...]`)로 락(lock) 하에 역할별 큐를 라우팅하는 `RoutingFakeLLM` 패턴을 쓰면 병렬 워커도 100% 결정적으로 CI 검증할 수 있습니다.

---

## 3방식 비교와 7계층 프로덕션 장애 대응·CI 캡스톤 (`PI-33` · `PI-34`)

### 1. 세 가지 확장 방식 최종 요약 ([PI-33](../../../examples/pi/33-combined-three-ways-comparison/))

| 기준 | Skill (`scripts/`) | QuickJS Codemode MCP | TypeScript Extension |
|---|---|---|---|
| **초기 `tools` 스키마** | **2,956 B** (최소) | **4,767 B** (도구 수 증가해도 고정) | **3,369 B** (+413 B/도구) |
| **배치 2건 감사 턴 수** | 3턴 | **2턴 (`Promise.all`)** | 3턴 |
| **강점** | 이식성 최고, 코드 진입장벽 최소 | 대형 사내 API 통합, 1턴 교차 조인 | 강제 차단·마스킹·플래그·UI·인프로세스 저지연 |

### 2. 프로덕션 7계층 종합 캡스톤 ([PI-34](../../../examples/pi/34-combined-incident-and-ci-platform/))

실무에서는 한 가지 레이어만 고르지 않고 아래 7계층을 하나의 팀 키트로 조합합니다.

```text
  pi --approve --env-tier prod --session-dir ./sessions --name inc-2042 \
     -p "/postmortem INC-2042 payment-gateway"

  [1] Project Trust     ── --no-approve 시 프로젝트 전체 차단 & 기본 4도구 안전 폴백
  [2] settings.json     ── defaultTools(["-edit","-write","+grep","+codemode"]) + shellCommandPrefix
  [3] Skill & Prompt    ── incident-triage 런북 스킬 + /postmortem INC-2042 payment-gateway 템플릿
  [4] Dual Codemode MCP ── logs + metrics 2개 서버를 단일 턴 Promise.all + 후속 get_trace 체이닝
  [5] Extension Guard   ── --env-tier 플래그 + before_agent_start 주입 + .env/rm -rf 차단
  [6] Recursive Redact  ── tool_result에서 content·details·structuredContent 재귀 마스킹 + parentToolCallId 감사
  [7] Session & Export  ── 영속 JSONL 저장 → pi --export 단일 HTML 보고서 (원문 시크릿 0건 보장!)
```

---

## TypeScript SDK 임베딩 개요

CLI 프로세스(`--mode rpc`) 대신 Node.js/Bun 애플리케이션 내부에서 Pi 에이전트 세션을 직접 생성·제어하려면 `@earendil-works/pi-coding-agent` TypeScript SDK를 임포트합니다.

```ts
// TypeScript SDK 인프로세스 임베딩 개념 골격 (Node.js / Bun)
import {
  createAgentSession,
  DefaultResourceLoader,
  ModelRegistry,
  SessionManager,
} from "@earendil-works/pi-coding-agent";

const resourceLoader = new DefaultResourceLoader({ cwd: process.cwd(), trustProject: true });
const modelRegistry = new ModelRegistry({ agentDir: process.env.PI_CODING_AGENT_DIR });
const sessionManager = SessionManager.inMemory(); // 또는 영속 트리 JSONL SessionManager.open(...)

const { session } = await createAgentSession({ resourceLoader, modelRegistry, sessionManager });
const unsub = session.subscribe((event) => {
  if (event.type === "message_update") { /* 스트리밍 UI 갱신 */ }
});
await session.prompt("변경된 파일의 보안 위험을 요약해 줘");
unsub();
```

| 선택 기준 | `-p --mode json` | `--mode rpc` | TypeScript SDK |
|---|---|---|---|
| **언어 독립성** | 모든 언어 (셸/Python/Go) | 모든 언어 (stdin/stdout JSONL) | TypeScript / JavaScript 전용 |
| **다중 턴 · 실시간 `steer`** | 단발 실행 | **양방향 장기 세션** | **인프로세스 직접 메서드 호출** |
| **확장 UI 다이얼로그 연동** | 미지원 | `extension_ui_request`/`response` | 직접 UI 콜백 바인딩 |
| **프로세스 격리** | 프로세스 단위 격리 | 프로세스 단위 격리 | 호스트와 동일 프로세스 공유 |
| **추천 사용처** | CI 잡, DIY 서브에이전트 워커 | VS Code/JetBrains/웹 프런트엔드 | 자체 TS/Bun AI 제품 백엔드 |

---

## OpenCode v2 → Pi MCP 설정 빠른 이식표

| 항목 | OpenCode v2 (`opencode.jsonc`) | Pi (`mcp.json`) |
|---|---|---|
| 최상위 키 | `"mcp": { "servers": { ... } }` | `"mcpServers": { ... }` |
| 로컬 명령 | `"command": ["python3", "srv.py"]` | `"command": "python3", "args": ["srv.py"]` |
| 환경 변수 키 & 치환 | `"environment"` + `{env:NAME}` | `"env"` + `${NAME}` (또는 `!command`) |
| 원격 HTTP 서버 | `"type": "remote", "url": "..."` | `"url": "..."` (Streamable HTTP, `type: "sse"` 거부) |
| 도구 노출 제어 | `"codemode": true\|false`, `permissions` `deny` | `"exposure": "codemode"\|"deferred"\|"direct"\|"hidden"`, `"toolExposure"` |

---

## 체계적 30초 진단 플로우차트 & 10초 핵심 진단 명령

문제가 생겼을 때 **Trust 경계 ↔ 설정·프롬프트 ↔ MCP/Codemode ↔ Extension/RPC** 중 어느 층에서 발생했는지 30초 안에 분리하세요.

```text
  [문제 발생]
       │
       ├── 1) 프로젝트 .pi/* 설정·확장·MCP·스킬이 아예 안 읽히는가?
       │       └─→ [Project Trust 층]
       │            · 비대화형 실행이면 --approve 누락 여부 확인
       │            · pi mcp list / pi list는 trust.json 직접 확인!
       │            · AGENTS.md만 차단할 때는 --no-context-files (-nc)
       │
       ├── 2) CLI 플래그·모델·도구 구성이 의도와 다른가?
       │       └─→ [설정·모델·플래그 층]
       │            · pi --approve --help (등록된 커스텀 플래그 확인)
       │            · pi --approve --list-models (물리/가상/동적 프로바이더 확인)
       │            · boolean 확장 플래그 뒤에 -- 또는 =true 있는지 확인
       │            · --append-system-prompt가 APPEND_SYSTEM.md를 대체했는지 확인
       │
       ├── 3) MCP 연결 실패 또는 Codemode 스크립트 오류인가?
       │       └─→ [MCP · Codemode 층]
       │            · PI_CODING_AGENT_DIR=... pi mcp list --json (state / error / note 확인)
       │            · printf '{"jsonrpc":"2.0",...}\n' | python3 server.py (stdout 오염 1초 확인)
       │            · 첫 턴 ALL_TOOLS 대신 await api("<server>"), // @options 1번 줄 확인
       │
       └── 4) 확장 훅·패키지·RPC가 기대와 다른가?
               └─→ [Extension · Package · RPC 층]
                    · "typebox" import 및 peerDependencies: "*" 확인
                    · 패키지 필터에 베어 디렉터리 대신 glob("extensions/*.ts") 확인
                    · RPC는 LF 바이너리 프레이밍 + id 매칭 + agent_settled 대기 확인
```

### 모델 없이 10초 만에 확인하는 핵심 진단 명령 모음

```bash
pi --version                                              # 1.11.0 확인
pi --approve --help | grep -E "guard-mode|profile"        # 확장 커스텀 CLI 플래그 등록 여부
pi --approve --list-models                                # models.json + registerProvider + Virtual Model 확인
PI_CODING_AGENT_DIR=~/.pi/agent pi mcp list --json        # 모든 MCP 서버 state·error·resources·trust note 진단
pi list --approve                                         # 설치된 전역·로컬 Pi Package 목록 확인
node --test examples/pi/28-extension-danger-rules-and-testing/tests/rules.test.mjs  # 0.1초 규칙 엔진 회귀 테스트
python3 tools/run_checks.py pi                            # 34개 전체 예제 결정적 자동 검증
```

---

## 종합 트러블슈팅 사전 (`pi 1.11.0` 실측 25선)

34개 예제(`PI-01`~`PI-34`)를 실제 `pi 1.11.0` 바이너리에서 검증하며 확인한 **증상 → 원인 → 해결** 전체 사전입니다.

### A. 설정 · 모델 · 신뢰 · 세션 문제

| 증상 / 오류 | 원인 (`pi 1.11.0` 실측) | 확인 및 해결 |
|---|---|---|
| `-p` / `--mode json` / `--mode rpc`에서 `.pi/` 설정·확장·MCP가 전혀 로드되지 않음 | 비대화형 모드에서는 Project Trust 프롬프트를 띄울 수 없어 기본 비승인(스킵)됨 ([PI-01](../../../examples/pi/01-settings-and-trust/), [PI-17](../../../examples/pi/17-project-trust-boundary-matrix/)) | 명령에 **`--approve`** (`-a`) 명시 (또는 신뢰 전용 환경에서만 전역 `defaultProjectTrust: "always"`) |
| `.pi/settings.json`에 `"defaultProjectTrust": "always"`를 적었는데 무시됨 | 프로젝트가 스스로를 승인하는 보안 우회를 막기 위해 프로젝트 설정의 `defaultProjectTrust`는 무시됨 ([PI-17](../../../examples/pi/17-project-trust-boundary-matrix/)) | 전역 `~/.pi/agent/settings.json`에만 설정하거나 CLI `--approve` 사용 |
| `--no-approve`로 실행했는데도 프로젝트 `AGENTS.md` 내용이 시스템 프롬프트에 들어옴 | `AGENTS.md` / `CLAUDE.md`는 Project Trust 대상이 아님 ([PI-15](../../../examples/pi/15-settings-precedence-and-shell/), [PI-17](../../../examples/pi/17-project-trust-boundary-matrix/)) | 낯선 저장소에서는 반드시 **`--no-approve --no-context-files`** (`-na -nc`) 함께 사용 |
| `--append-system-prompt`를 하나 추가했더니 `.pi/APPEND_SYSTEM.md`가 사라짐 | `--append-system-prompt`는 `APPEND_SYSTEM.md`에 덧붙이는 것이 아니라 **전체 대체**함 ([PI-15](../../../examples/pi/15-settings-precedence-and-shell/)) | `--append-system-prompt .pi/APPEND_SYSTEM.md --append-system-prompt "추가 지시"`로 복수 지정하거나 상시 규약은 `AGENTS.md` 사용 |
| `defaultTools`나 `--tools`에 `read,+grep`을 적었더니 거부됨 | 평문 allowlist와 `+`/`-` 델타 표기는 혼합 불가 ([PI-15](../../../examples/pi/15-settings-precedence-and-shell/)) | 전체 교체(`read,grep`) 또는 순수 델타(`+grep,-write`) 중 한 가지만 사용 |
| `shellCommandPrefix`에 정의한 `alias`가 `bash` 도구에서 `command not found` | 비대화형 `bash -c`는 기본적으로 alias 확장이 꺼져 있음 ([PI-15](../../../examples/pi/15-settings-precedence-and-shell/)) | prefix 앞부분에 **`shopt -s expand_aliases;`** 추가 |
| `registerVirtualModel`에서 레벨을 지정 안 했는데 항상 `high`로 라우팅됨 | 기본 `defaultThinkingLevel`은 `"medium"`인데 `thinkingLevels: ["low", "high"]`에 `"medium"`이 빠져 `"high"`로 상향 클램핑됨 ([PI-16](../../../examples/pi/16-virtual-model-router/)) | `thinkingLevels: ["low", "medium", "high"]`로 `"medium"` 포함 |
| RPC `set_thinking_level("high")`나 `--thinking high`가 `"off"`로 되돌아감 | `models.json` 해당 모델에 `"reasoning": true`가 없음 ([PI-31](../../../examples/pi/31-rpc-bidirectional-control-and-steer/)) | `models.json` 모델 항목에 `"reasoning": true` 설정 |
| `pi --agent-dir /tmp/a mcp list --json`에서 플래그 오류 | 서브커맨드(`mcp`, `install`, `list`, `config`)는 최상위 옵션 배치가 제한적 | 환경 변수 **`PI_CODING_AGENT_DIR=/tmp/a pi mcp list --json`** 사용 |

### B. 프롬프트 템플릿 · `@file` · 스킬 · 플래그 문제

| 증상 / 오류 | 원인 (`pi 1.11.0` 실측) | 확인 및 해결 |
|---|---|---|
| `.pi/prompts/security/incident.md`를 만들었는데 `/incident`가 안 뜸 | 기본 탐색은 `.pi/prompts/*.md` 직계 파일만 스캔 ([PI-19](../../../examples/pi/19-prompt-templates-and-at-files/)) | `.pi/settings.json`에 `"prompts": ["prompts/security"]` 추가 (등록 이름은 파일 스템 `/incident`) |
| `pi @spec.md "/release-check ..."`에서 템플릿이 확장되지 않고 원문 전송됨 | `@file`이 맨 앞에 `<file>` 블록을 붙여 첫 문자가 `/`가 아니게 됨 ([PI-19](../../../examples/pi/19-prompt-templates-and-at-files/)) | 템플릿 인자로 파일 경로를 넘기거나 `@file`은 일반 자연어 프롬프트와 사용 |
| `pi --approve --strict-audit "프롬프트"` 실행 시 LLM 요청 0건으로 종료됨 | 1차 CLI 파서가 확장 로드 전이라 boolean 플래그 뒤의 `"프롬프트"`를 플래그 값으로 소비함 ([PI-19](../../../examples/pi/19-prompt-templates-and-at-files/)) | **`--strict-audit -- "프롬프트"`** 또는 **`--strict-audit=true "프롬프트"`** 사용 |
| `pi.getFlag("guard-mode")`가 항상 기본값만 반환함 | 확장 팩토리 본문 시점은 CLI 파싱 완료 전 ([PI-19](../../../examples/pi/19-prompt-templates-and-at-files/), [PI-28](../../../examples/pi/28-extension-danger-rules-and-testing/)) | `session_start`, `before_agent_start`, `tool_call` 등 이벤트 핸들러 안에서 조회 |
| 작성한 스킬이 모델 목록에 안 보이거나 무시됨 | `description` 누락/공백(조용히 스킵됨) 또는 `disable-model-invocation: true` 설정 ([PI-04](../../../examples/pi/04-skills-and-manual/), [PI-18](../../../examples/pi/18-skill-domain-pack-and-scripts/)) | `description`에 무엇+언제+키워드 3요소 기입, 수동 스킬은 `/skill:<name>`으로 호출 |

### C. MCP · QuickJS Codemode 문제

| 증상 / 오류 | 원인 (`pi 1.11.0` 실측) | 확인 및 해결 |
|---|---|---|
| `pi mcp list --json`에서 프로젝트 `.pi/mcp.json`이 무시되고 `"not trusted"` note 출력 | `pi mcp list`는 `settings.defaultProjectTrust`가 아니라 `~/.pi/agent/trust.json`을 직접 확인 ([PI-20](../../../examples/pi/20-mcp-http-and-cli-lifecycle/)) | 대화형 `pi`에서 `/trust` 승인해 `trust.json`에 등록하거나 전역 `mcp.json` 확인 |
| 로컬 stdio MCP가 `MCP request timed out` 실패 | 개행 없는 디버그 출력(`print(..., end="")`)이 JSON-RPC 응답 줄을 오염시킴 ([PI-23](../../../examples/pi/23-mcp-pitfalls-and-recovery/)) | 모든 로그는 `sys.stderr`로 분리, `initialize` 1줄 파이프로 첫 줄 순수 JSON 검증 |
| `codemode` 도구 호출 시 파라미터 스키마 검증 실패 | 파라미터 키 이름이 `script`가 아니라 **`code`** ([PI-06](../../../examples/pi/06-codemode-sandbox/)) | `{ "code": "return await tools.mcp__..." }` 사용 |
| 첫 턴 `codemode`에서 `ALL_TOOLS`에 MCP 서버 도구가 비어 있음 | `direct` 도구가 없는 `codemode`/`deferred` 서버는 백그라운드 비동기 연결됨 ([PI-22](../../../examples/pi/22-codemode-discovery-and-limits/)) | 첫 턴에는 pending namespace를 자동 대기하는 **`await api("<server>")`** 사용 |
| `// @options: {...}`를 넣었는데 실행 전 거부 오류 | `// @options:` 헤더가 2번 줄 이후에 배치됨 ([PI-22](../../../examples/pi/22-codemode-discovery-and-limits/)) | 빈 줄·주석 없이 스크립트 **1번 줄**에 배치 |
| 원격 HTTP MCP가 재기동 후 세션 복구에 실패함 | 재기동 후 만료된 `Mcp-Session-Id`에 `404` 대신 다른 에러를 반환하거나 하드 TCP 리셋 발생 ([PI-20](../../../examples/pi/20-mcp-http-and-cli-lifecycle/)) | 세션형 HTTP MCP 서버는 알 수 없는 `Mcp-Session-Id`에 **HTTP `404`**를 반환해 자동 재초기화 유도 |

### D. Extensions · Packages · RPC · 서브에이전트 문제

| 증상 / 오류 | 원인 (`pi 1.11.0` 실측) | 확인 및 해결 |
|---|---|---|
| 확장에서 `@sinclair/typebox` import 실패 또는 패키지 중복 경고 | Pi 호스트 모듈명은 `"typebox"`이며 패키지는 `peerDependencies: "*"`가 필수 ([PI-08](../../../examples/pi/08-extension-custom-tool/), [PI-09](../../../examples/pi/09-pi-package-bundle/)) | `import { Type } from "typebox"` 사용, `package.json`에서 `peerDependencies: "*"`로 이동 |
| `tool_result` 마스킹 후 `codemode`에서 `structuredContent`가 사라짐 | `tool_result`에서 `{ content }`만 반환하면 기존 `structuredContent`가 드롭됨 ([PI-34](../../../examples/pi/34-combined-incident-and-ci-platform/)) | `event.structuredContent !== undefined`일 때 함께 재귀 마스킹해 반환 객체에 포함 |
| 내장 `read` 오버라이드 후 시스템 프롬프트의 `read` 안내가 사라짐 | `renderCall`/`renderResult`는 상속되지만 `promptSnippet`/`promptGuidelines`는 미상속 ([PI-25](../../../examples/pi/25-extension-builtin-tool-override/)) | 오버라이드 `registerTool` 정의에 `promptSnippet`과 `promptGuidelines` 명시 |
| 소규모 세션에서 `/compact`나 RPC `compact`가 요약 구간을 못 만듦 | `compaction.keepRecentTokens` 기본값이 `20000` 토큰 ([PI-26](../../../examples/pi/26-extension-compaction-and-context-hook/)) | 테스트/짧은 세션에서는 `.pi/settings.json`에서 `compaction.keepRecentTokens` 하향 조정 |
| `.pi/settings.json` 패키지 필터 `"extensions": ["extensions"]`에 아무것도 안 로드됨 | 설정 필터는 디렉터리가 아니라 파일 경로 glob 매칭을 수행 ([PI-30](../../../examples/pi/30-package-install-lifecycle-and-filtering/)) | **`["extensions/*.ts", "!extensions/deprecated.ts"]`** 또는 `["extensions/**"]` glob 사용 |
| Extension에서 `process.argv[1]`로 자식 `pi` 워커를 스폰하면 실패함 | Bun 단일 바이너리의 가상 경로(`/$bunfs/root/...`)가 `argv[1]`에 들어 있음 ([PI-32](../../../examples/pi/32-diy-subagent-worker-pool/)) | `getPiInvocation()`으로 `/$bunfs/root/` 검사 후 `process.execPath` 직접 실행 |
| RPC 클라이언트에서 `agent_end` 직후 다음 명령을 보냈더니 `steer`/재시도와 충돌 | `agent_end`는 저수준 루프 종료일 뿐 완전 유휴 시그널이 아님 ([PI-31](../../../examples/pi/31-rpc-bidirectional-control-and-steer/)) | 반드시 **`agent_settled`** 이벤트를 완료 경계로 대기 |
