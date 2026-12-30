# 0. Pi의 철학과 아키텍처 (`pi 1.11.0`)

이 문서는 **Pi(`@earendil-works/pi-coding-agent`, 기준 버전 `1.11.0`)**가 왜 다른 코딩 에이전트와 정반대의 설계 철학 — **극단적 미니멀 코어(Minimal Core)** — 을 선택했는지, 5가지 실행 인터페이스, 트리형 JSONL 세션 엔진, 그리고 5계층 커스터마이징 의사결정 매트릭스까지 전체 지도를 제시합니다.
모든 동작과 수치는 실제 **`pi 1.11.0`** 바이너리에서 직접 실행해 검증했습니다.

관련 예제: [PI-14 트리형 세션·포크·HTML 내보내기](../../../examples/pi/14-session-tree-fork-export/) · [PI-32 DIY 병렬 서브에이전트 워커 풀](../../../examples/pi/32-diy-subagent-worker-pool/) · [PI-33 세 가지 확장 방식 정량 비교](../../../examples/pi/33-combined-three-ways-comparison/)

---

## 왜 극단적 미니멀 코어(Minimal Core)인가?

최근의 AI 코딩 하네스 대부분은 "더 많은 내장 기능" 경쟁으로 흐르고 있습니다. 내장 서브에이전트, 내장 플랜 모드, 백그라운드 데몬, 수십 개의 기본 도구, 자체 권한 DSL과 대시보드를 코어에 모두 넣습니다. 처음엔 편하지만, 팀의 워크플로가 조금만 달라지면 **코어가 강요하는 추상화와 싸워야 하고**, 도구 스키마만으로도 매 턴 수천~수만 바이트의 컨텍스트가 고정 소비됩니다.

Pi는 정반대 원칙을 세웁니다: **"코어는 가장 작고 안정적인 실행 커널만 제공하고, 워크플로는 사용자가 코드로 조립한다."**

### 1. 기본 도구는 단 4개 — `grep`·`find`·`ls`조차 Opt-In

Pi를 기본 설정으로 실행하면 LLM에 선언되는 도구는 정확히 **4개**뿐입니다([PI-01](../../../examples/pi/01-settings-and-trust/), [PI-33](../../../examples/pi/33-combined-three-ways-comparison/) 실측).

| 도구 분류 | 기본 상태 (`pi 1.11.0`) | 도구 이름 | 설계 이유 |
|---|---|---|---|
| **기본 4도구** | **활성 (기본값)** | `read`, `bash`, `edit`, `write` | 파일 읽기·수정·생성·명령 실행의 최소 완전 집합. 전체 `tools` JSON 스키마가 단 **2,956 B** |
| **보조 읽기 도구** | **비활성 (Opt-In)** | `grep`, `find`, `ls` | `bash`가 있는 환경에서는 중복 가능. 읽기 전용 에이전트·워커에서만 `defaultTools: ["+grep", "+find", "+ls"]` 또는 `--tools`로 활성화 |
| **MCP 연동 도구** | **MCP 연결 시 조건부 활성** | `codemode`, `tool_search`, `list_mcp_resources`, `read_mcp_resource` | MCP 서버를 쓰지 않으면 단 1바이트도 컨텍스트에 추가되지 않음 |

OpenCode v2의 기본 12개 도구 스키마가 **14,073 B(~14 KB)**인 데 비해, Pi의 기본 4개 도구 스키마는 **2,956 B(~2.9 KB)**로 약 **1/5 수준**입니다. 작고 깔끔한 시스템 프롬프트와 도구 표면적은 모델의 도구 선택 정확도와 토큰 비용 모두에 직접적인 이점을 줍니다.

#### 기본 4도구 + Opt-In 3도구 실무 조합 가이드

| 상황 / 역할 | 권장 도구 구성 (`defaultTools` 또는 `--tools`) | 효과 |
|---|---|---|
| **일반 개발자 대화형 세션** | 기본 4도구 (`read`, `bash`, `edit`, `write`) | 최소 스키마(2.9 KB)로 모든 코딩·테스트·Git 작업 수행 |
| **읽기 전용 코드 리뷰어 / 분석 워커** | `--tools read,grep,find,ls` (`bash`/`edit`/`write` 제거) | 디스크 변경·명령 실행 원천 차단, 탐색 도구만 정밀 제공 ([PI-32](../../../examples/pi/32-diy-subagent-worker-pool/)) |
| **운영 장애 트리아지 세션** | `defaultTools: ["-edit", "-write", "+grep", "+codemode"]` | 코드 수정은 차단하면서 `grep`·`bash`(진단)·MCP Codemode만 허용 ([PI-34](../../../examples/pi/34-combined-incident-and-ci-platform/)) |
| **경로 감옥 커스텀 도구 전용** | `--no-builtin-tools` (`-nbt`) + 확장 오버라이드 | 내장 도구 전부 숨기고 확장이 정의한 `read`(경로 감옥)·전용 도구만 노출 ([PI-25](../../../examples/pi/25-extension-builtin-tool-override/)) |
| **순수 텍스트 요약 · 번역 배치** | `--no-tools` (`-nt`) | 도구 스키마 0 B, 순수 언어 모델 호출만 수행 |

### 2. 의도적으로 코어에 넣지 않은 것들 — 그리고 Pi식 해법

Pi가 코어에 넣지 않은 기능과, 필요할 때 팀이 조립하는 공식 패턴은 다음과 같습니다.

| 타 하네스의 내장 기능 | Pi 코어 상태 | Pi식 조립 패턴 | 검증 예제 |
|---|---|---|---|
| **내장 서브에이전트(`subagent`/`Task`)** | **없음** | Extension(`pi.registerTool`)에서 `pi -p --mode json --no-session --no-approve --tools read,grep,find,ls` 병렬 스폰 | [PI-32](../../../examples/pi/32-diy-subagent-worker-pool/) |
| **내장 플랜 모드(Plan Mode)** | **없음** | `pi.setActiveTools()`로 `research`(읽기 전용) ↔ `execute`(쓰기/배포) 단계 전환 + `registerVirtualModel`로 단계별 모델 교체 | [PI-16](../../../examples/pi/16-virtual-model-router/) · [PI-24](../../../examples/pi/24-extension-dynamic-tools-and-mcp/) |
| **공유 백그라운드 데몬** | **없음** | 프로세스 1개 = 세션 1개(완전 격리, 포트·데몬 충돌 0). 장기 제어는 `pi --mode rpc`로 호스트 앱이 직접 관리 | [PI-10](../../../examples/pi/10-rpc-and-combined/) · [PI-31](../../../examples/pi/31-rpc-bidirectional-control-and-steer/) |
| **복잡한 정적 권한 DSL** | **없음** | Project Trust(`--approve`/`--no-approve`) + `tool_call` TypeScript 훅으로 팀 규칙 엔진(AST·정규식·외부 API) 직접 작성 + `node --test` 단위 테스트 | [PI-07](../../../examples/pi/07-extension-tool-guard/) · [PI-17](../../../examples/pi/17-project-trust-boundary-matrix/) · [PI-28](../../../examples/pi/28-extension-danger-rules-and-testing/) |
| **고정된 컨텍스트 압축 방식** | **교체 가능** | `context` 비파괴 프루닝 훅 + `session_before_compact` 커스텀 결정적/모델 요약기 | [PI-26](../../../examples/pi/26-extension-compaction-and-context-hook/) |

> **왜 DIY 서브에이전트가 강점인가? ([PI-32](../../../examples/pi/32-diy-subagent-worker-pool/))**
> 약 160줄의 `.pi/extensions/subagent-pool.ts`만으로 읽기 전용 도구 격리(`--tools read,grep,find,ls`), 무한 재귀 차단(`--no-approve`), 임시 세션 무오염(`--no-session --offline`), 부모 `AbortSignal` → 자식 `SIGTERM` 취소 전파, 팀 전용 JSON 결과 집계 포맷까지 **블랙박스 없이 100% 제어**할 수 있습니다.

---

## 3대 하네스 아키텍처 한눈에 비교

세미나에서 다루는 세 하네스 중 Pi의 위치를 정확히 이해하면 어떤 팀에 Pi가 최적인지 바로 판단할 수 있습니다.

| 비교 축 | OpenCode v2 (`v2.6.7`) | **Pi (`1.11.0`)** | Oh My Pi (`omp`) |
|---|---|---|---|
| **핵심 철학** | 공유 서비스 + 정책 중심 올인원 | **극단적 미니멀 코어 + 코드 조합** | Pi 포크 + 배터리 포함(LSP·TTSR·서브에이전트 내장) |
| **실행 아키텍처** | 공유 백그라운드 데몬 + HTTP `serve` + `--standalone` | **단일 프로세스(데몬 없음)** + `--mode json/rpc` + TS SDK | 단일 프로세스 + 내장 LSP/TTSR/워커 |
| **기본 도구 수** | 12개 (~14 KB) | **4개 (`read`, `bash`, `edit`, `write`, ~2.9 KB)** | 다수 내장 (LSP·브라우저·태스크 포함) |
| **신뢰 경계** | 5계층 설정 + `permissions`/`policies` | **Project Trust (`trust.json`, `--approve`/`--no-approve`)** | 프로필·설정 규칙 + TTSR |
| **MCP 최적화** | Code Mode (`execute`, 기본 활성) | **QuickJS `codemode` + 4종 `exposure` + `store()`/`load()`** | MCP + 확장 도구 |
| **확장 API** | `Plugin.define(ctx)` (26개 `ctx`) | **`ExtensionAPI(pi)` + `typebox` + TUI/RPC UI + Virtual Model** | 확장 + TTSR 규칙 |
| **세션 저장소** | SQLite DB | **트리형 JSONL 파일 (Git 친화 · `--export` 단일 HTML)** | JSONL 세션 |
| **최적 사용처** | 중앙 정책·공유 서버 기반 기업 팀 | **가벼운 CLI · 커스텀 IDE/CI 임베딩 · 정밀한 코드 제어 팀** | 설정 최소화 + 풍부한 내장 기능 선호 개발자 |

---

## 5가지 실행 인터페이스(Execution Modes)

Pi는 **동일한 코어 에이전트 엔진과 동일한 확장/스킬/MCP 파이프라인**을 5가지 인터페이스로 제공합니다. 프로토타입에서 CI·IDE 임베딩까지 도구를 바꿀 필요가 없습니다.

```text
                    ┌──────────────────────────────────────────┐
                    │   Pi Core Engine (@earendil-works/pi)    │
                    │  Settings · Trust · Skills · MCP · Ext   │
                    │  Tree JSONL Session · QuickJS Codemode   │
                    └────────────────────┬─────────────────────┘
                                         │
       ┌───────────────┬─────────────────┼─────────────────┬──────────────────┐
       ▼               ▼                 ▼                 ▼                  ▼
  [1] 대화형 TUI  [2] Print (-p)   [3] JSON 스트림    [4] 양방향 RPC     [5] TypeScript SDK
  `pi`            `pi -p "..."`    `pi -p --mode json` `pi --mode rpc`   `createAgentSession()`
  개발자 일상     1회성 파이프     CI 로그·워커 파싱   IDE·웹UI·실시간    커스텀 앱 내부 임베딩
  /tree, /fork    텍스트 최종답    JSONL 이벤트 스트림 `steer`·UI 왕복    인프로세스 완전 제어
```

| 모드 | 실행 방법 | 입출력 프로토콜 | 주요 용도 & 대표 예제 |
|---|---|---|---|
| **1. 대화형 TUI** | `pi` (`--tui-mode fullscreen\|regular`) | 터미널 UI, `/tree`·`/fork`·`/compact`·`/trust`·`/mcp`, OKHSL 테마, `keybindings.json` | 일상 인터랙티브 코딩 ([PI-29](../../../examples/pi/29-tui-themes-keybindings-and-rpc-ui/)) |
| **2. Print 모드** | `pi -p "프롬프트"` | 최종 응답 텍스트를 stdout에 출력 후 종료 | 셸 파이프, 1회성 요약, Git 훅 |
| **3. JSON 스트림** | `pi -p --mode json "프롬프트"` | stdout에 `session`·`agent_start`·`turn_start`·`message_*`·`tool_execution_*`·`agent_end` JSONL 발행 | CI 파싱, DIY 서브에이전트 워커 ([PI-02](../../../examples/pi/02-models-and-provider/), [PI-32](../../../examples/pi/32-diy-subagent-worker-pool/)) |
| **4. 양방향 RPC** | `pi --mode rpc` | stdin/stdout 엄격 LF(`\n`) JSONL 명령·응답(`id` 매칭), 실시간 `steer`, `extension_ui_request`/`response`, `agent_settled` | IDE 플러그인, 웹 UI, 오케스트레이터 ([PI-10](../../../examples/pi/10-rpc-and-combined/), [PI-29](../../../examples/pi/29-tui-themes-keybindings-and-rpc-ui/), [PI-31](../../../examples/pi/31-rpc-bidirectional-control-and-steer/)) |
| **5. TypeScript SDK** | `import { createAgentSession } from "@earendil-works/pi-coding-agent"` | 인프로세스 JS/TS API (`SessionManager`, `DefaultResourceLoader`, `ModelRegistry`) | 자체 AI 제품·내부 개발자 포털 백엔드 임베딩 ([5장](05-automation-and-troubleshooting.md)) |

> **중요**: 비대화형 모드(`-p`, `--mode json`, `--mode rpc`)에서는 사용자에게 Project Trust 확인창을 띄울 수 없습니다. 프로젝트 `.pi/` 리소스를 쓰려면 **`--approve`**(`-a`), 무시하려면 **`--no-approve`**(`-na`)를 명시하세요([1장](01-settings-models-and-trust.md)).

---

## 트리형 JSONL 세션 엔진 (`PI-14` · `PI-26`)

많은 에이전트가 대화를 단순 선형 배열이나 바이너리 DB에 저장해 과거 시점에서 다른 가설을 시험하기 어렵습니다. **Pi의 모든 세션은 `id`와 `parentId`를 갖는 트리(DAG) 구조의 Append-Only JSONL 파일**입니다.

```text
  ~/.pi/agent/sessions/<encoded-cwd>/<timestamp>_<uuid>.jsonl
  (또는 --session-dir <dir> / PI_CODING_AGENT_SESSION_DIR)

  Line 1: {"type":"session","version":3,"id":"sess-...","cwd":"..."}
  Line 2: {"type":"model_change","id":"e1","parentId":null,"provider":"fake","modelId":"echo"}
  Line 3: {"type":"message","id":"e2","parentId":"e1","message":{"role":"user",...}}
  Line 4: {"type":"message","id":"e3","parentId":"e2","message":{"role":"assistant",...}}
             │
             ├── (원본 브랜치)    {"id":"e4","parentId":"e3", ...}  ──► /tree로 언제든 복귀
             ├── (인플레이스 분기) {"id":"e5","parentId":"e3", ...}  ──► 새 가설 탐색
             └── (확장 상태 엔트리){"type":"custom","customType":"owner_lookup","parentId":"e5","data":{...}}
```

### 세션 JSONL 엔트리 주요 `type`

| 엔트리 `type` | 기록 내용 | LLM 컨텍스트 포함 여부 |
|---|---|---|
| `session` | 파일 헤더(세션 ID, 버전, `cwd`, 시작 시각) | 메타데이터(미포함) |
| `message` | `user`, `assistant`, `toolResult`, `bashExecution` 대화 턴 | **포함** (현재 활성 브랜치만) |
| `model_change` / `thinking_level_change` | 선택된 모델(가상 모델 포함) 및 사고 레벨 변경 이력 | 메타데이터 |
| `compaction` | 요약 텍스트(`summary`), `firstKeptEntryId`, `tokensBefore` | **요약문으로 이전 구간 대체** |
| `custom` | `pi.appendEntry(customType, data)`가 기록한 확장 전용 상태 (예: `pi.virtual-model-state`, `owner_lookup`, `codemode-store`) | **미포함** (`getBranch()`로 코드만 복원) |

### 핵심 세션 조작 명령 ([PI-14](../../../examples/pi/14-session-tree-fork-export/) 실증)

```bash
# 1) 이름과 지정 디렉터리에 영속 세션 생성
pi --approve --session-dir ./sessions --name inc-2042 -p "초기 로그 분석해줘"

# 2) 가장 최근 세션 이어가기 (-c / --continue) 또는 특정 파일/ID 열기 (--session)
pi --approve --session-dir ./sessions --continue -p "후속 조치 정리해줘"
pi --approve --session ./sessions/<file>.jsonl -p "원인만 다시 요약해줘"

# 3) 원본 파일을 1바이트도 건드리지 않고 새 세션 파일로 분기 (--fork)
pi --approve --session-dir ./sessions --fork ./sessions/<orig>.jsonl -p "다른 가설로 검증해줘"

# 4) 세션 전체를 팀원과 브라우저로 공유할 수 있는 자체 완결 단일 HTML로 내보내기 (--export)
pi --export ./sessions/<forked>.jsonl ./report.html

# 5) 디스크에 세션을 남기지 않는 일회성 실행 (CI · 테스트 · 서브에이전트 워커)
pi --no-session --offline --no-approve -p "요약만 출력"
```

### 실무 핵심 규칙 3가지

1. **`--fork`는 원본 불변 보장**: [PI-14](../../../examples/pi/14-session-tree-fork-export/)에서 검증했듯 `--fork <orig.jsonl>`을 실행하면 원본 파일의 줄 수와 내용이 1바이트도 변하지 않고 새 `.jsonl` 파일이 생성되어 이전 대화 + 새 대화를 모두 품습니다.
2. **`--export`는 자체 완결 단일 HTML**: 별도 서버 없이 브라우저에서 바로 열리는 단일 HTML 파일(세션 JSONL 페이로드가 Base64 등으로 내장됨)을 생성합니다. [PI-34](../../../examples/pi/34-combined-incident-and-ci-platform/)처럼 `tool_result` 시크릿 마스킹을 결합하면 감사·포스트모템 공유용 보고서로 바로 첨부할 수 있습니다.
3. **확장 상태 복원은 `getEntries()`가 아니라 `getBranch()`**: `/tree`로 과거 노드로 되감아 새 가지를 땄을 때 버려진 가지의 `custom` 엔트리가 섞이지 않도록, 확장은 항상 `ctx.sessionManager.getBranch()`를 순회해 상태를 복원해야 합니다([PI-26](../../../examples/pi/26-extension-compaction-and-context-hook/)).

### 세션 재개·분기 CLI 플래그 완전 비교

| 플래그 | 동작 | 원본 세션 변경 여부 | 주 용도 |
|---|---|---|---|
| `--continue` (`-c`) | 현재 작업 디렉터리의 가장 최근 세션을 이어서 실행 | 원본 JSONL에 append | 어제 작업하던 대화 즉시 재개 |
| `--resume` (`-r`) | 대화형 목록에서 이전 세션을 골라 열기 | 선택한 세션에 append | 여러 작업 스레드 중 선택 복귀 |
| `--session <path\|id>` | 파일 경로 또는 전체/부분 ID로 특정 세션 열기 | 지정 세션에 append | 자동화 스크립트의 고정 세션 재개 ([PI-26](../../../examples/pi/26-extension-compaction-and-context-hook/)) |
| `--session-id <id>` | 해당 ID 세션이 있으면 재개, 없으면 그 ID로 새로 생성 | 있으면 append / 없으면 생성 | 티켓·PR 번호와 1:1 매핑되는 멱등 세션 |
| `--fork <path\|id>` | 지정 세션의 이력을 복제한 **새 JSONL 파일**로 분기 | **원본 불변 (0 B 변경)** | 다른 수정 가설 실험, 안전한 A/B 비교 ([PI-14](../../../examples/pi/14-session-tree-fork-export/)) |
| `--no-session` | 세션 파일을 디스크에 저장하지 않음 (인메모리) | 저장 안 함 | CI 검사, `PiSandbox` 테스트, 병렬 워커 ([PI-32](../../../examples/pi/32-diy-subagent-worker-pool/)) |

### HTML 내보내기 보안 체크리스트

`pi --export`가 생성하는 HTML은 세션 JSONL 전체를 내장하므로, 외부 공유·이슈 첨부 전에 다음 3가지를 확인하세요.
- **시크릿 마스킹 선행**: `tool_result` 시크릿 재귀 마스킹 확장([PI-12](../../../examples/pi/12-extension-output-redaction/), [PI-34](../../../examples/pi/34-combined-incident-and-ci-platform/))이 켜진 상태에서 기록된 세션만 내보내야 HTML 내부 페이로드에도 API 키·JWT 원문이 0건으로 유지됩니다.
- **HTML 내보내기 후 검증**: CI에서는 `pi --export` 직후 생성된 HTML(및 내장 Base64 디코딩 결과)에 `sk-live-`·`Bearer eyJ` 패턴이 0건인지 grep/정규식으로 2차 확인하는 패턴([PI-34](../../../examples/pi/34-combined-incident-and-ci-platform/))을 권장합니다.
- **세션 디렉터리 격리**: 장애 대응이나 감사 전용 세션은 `--session-dir ./incident-sessions --name inc-2042`처럼 별도 폴더와 이름으로 관리하면 사후 아카이빙과 HTML 생성이 깔끔합니다.

---

## 5계층 커스터마이징 아키텍처와 의사결정 매트릭스

Pi에서 기능을 확장할 때는 **항상 가장 가벼운 레이어부터 시작**하는 것이 원칙입니다. 단순 반복 프롬프트를 위해 TypeScript 확장을 짜거나, 간단한 내부 훅을 위해 별도 MCP 프로세스를 띄울 필요가 없습니다.

```text
  가벼움 · 코드 0줄                                                   강력함 · 완전한 코드 제어
  ───────────────────────────────────────────────────────────────────────────────────────────▶
  [Layer 0]         [Layer 1]          [Layer 2]        [Layer 3]          [Layer 4]        [Layer 5]
  Settings &        Prompt Templates   Skills           MCP + Codemode     TS Extensions    Pi Packages
  Context Files     .pi/prompts/*.md   SKILL.md +       .pi/mcp.json +     .pi/extensions/  package.json
  settings.json                        references/      QuickJS sandbox    ExtensionAPI     "pi" manifest
  AGENTS.md                            scripts/                            TypeBox · UI     npm/git 배포
```

### 언제 어떤 레이어를 선택할 것인가?

| 요구사항 | 최적 레이어 | 선택 이유 | 피해야 할 오용 |
|---|---|---|---|
| 기본 도구 조합(`+grep`, `-write`), 셸 환경 prefix, 팀 코딩 규약 | **Layer 0: `settings.json` + `AGENTS.md`** | 코드 없이 선언적 제어, 전역/프로젝트 계층 분리 | 매 턴 바뀌는 동적 상태를 `AGENTS.md`에 수동 편집 |
| 인자만 바꿔 반복 실행하는 단축 `/명령` (`/review`, `/postmortem`) | **Layer 1: Prompt Templates** | 마크다운 1장으로 `$1`, `${1:-default}`, `${@:2:2}` 지원 | 복잡한 분기나 외부 API 호출을 템플릿에 억지로 넣기 |
| 체크리스트·루브릭·양식·결정적 CLI 스크립트 절차서 | **Layer 2: Skills** | 점진적 공개(초기 스키마 0 B 추가), `.agents/skills/` 타 하네스 공용 | `bash`가 제거된 읽기 전용 에이전트에서 스크립트 스킬 의존 |
| 사내 DB·티켓·모니터링·SaaS 연동, 다중 도구 배치 조인 | **Layer 3: MCP + QuickJS Codemode** | 표준 MCP 재사용, **도구 수 증가에도 스키마 크기 고정(O(1))**, `Promise.all` 1턴 조인 | 단순 로컬 가드/포맷터를 위해 별도 MCP 서버 운영 |
| **강제** 보안 차단(`.env`, 위험 명령), 시크릿 마스킹, 내장 도구 교체, 커스텀 플래그/UI/가상 모델 | **Layer 4: TypeScript Extensions** | 모델 의지와 무관하게 결정적 실행, 인프로세스 저지연, 전체 라이프사이클 훅 | `node_modules` 중복 설치(호스트 제공 `typebox` 직접 사용) |
| 위 리소스를 여러 저장소·팀에 버전 관리해 배포·선택 로드 | **Layer 5: Pi Packages** | `pi install`/`list`/`remove`, `pi config`, `!pattern` 정밀 필터링 | `peerDependencies` 대신 `dependencies`에 Pi 패키지 선언 |

### 동일 업무 3방식 정량 실측 (`PI-33`)

같은 릴리스 감사 업무(2개 릴리스의 버전·CHANGELOG·테스트·시크릿 4종 검사)를 3가지 레이어로 구현해 실제 `pi 1.11.0`에서 계측한 결과입니다([PI-33](../../../examples/pi/33-combined-three-ways-comparison/)).

| 지표 | Way 1: Skill (`scripts/`) | Way 2: Codemode MCP (6개 도구) | Way 3: TS Extension (`registerTool`) |
|---|---|---|---|
| **노출 도구 수 (`req.tools`)** | **4개** (추가 0) | **5개** (+`codemode`) | **5개** (+`release_audit`) |
| **`tools` JSON 스키마 크기** | **2,956 B** (+0 B) | **4,767 B** (+1,811 B 고정) | **3,369 B** (+413 B) |
| **2개 릴리스 감사 LLM 턴 수** | 3턴 (`bash` × 2 + 요약) | **2턴** (`Promise.all` 1턴 + 요약) | 3턴 (`release_audit` × 2 + 요약) |
| **`bash` 비활성 환경 동작** | 불가 (`bash` 의존) | **가능** | **가능** |
| **결정론 판정 일치율** | 100% (Python 코드) | 100% (MCP 서버 코드) | 100% (TS 확장 코드) |

핵심 교훈은 명확합니다. **스키마 최소화와 범용 이식성은 Skill**, **다수 도구 집약과 멀티 콜 1턴 배치는 Codemode MCP**, **강제 훅·저지연 인프로세스 제어는 Extension**이 가장 유리합니다. 실전 프로덕션 팀 키트([PI-34](../../../examples/pi/34-combined-incident-and-ci-platform/))는 이 레이어들을 상호 배타적이 아니라 **다중 방어 스택**으로 조합합니다.

---

## Minimal Core에서 팀 플랫폼을 조립하는 3단계 도입 로드맵

Pi를 팀에 도입할 때 처음부터 7계층을 전부 만들 필요는 없습니다. 아래 순서로 점진 확장하면 첫날부터 즉각적인 효과를 얻으면서 운영 리스크를 최소화할 수 있습니다.

| 단계 | 기간 | 도입하는 레이어 | 핵심 산출물 & 검증 기준 |
|---|---|---|---|
| **1단계: 표준화 & 무코드** | 1~2일 | `settings.json`, `AGENTS.md`, Prompt Templates, `.agents/skills/` | 팀 공통 `defaultTools`·`shellCommandPrefix` 정비, 자주 쓰는 리뷰/포스트모템 `/명령` 3~5개, 결정적 스크립트가 붙은 도메인 스킬 2개 ([PI-01](../../../examples/pi/01-settings-and-trust/), [PI-15](../../../examples/pi/15-settings-precedence-and-shell/), [PI-18](../../../examples/pi/18-skill-domain-pack-and-scripts/), [PI-19](../../../examples/pi/19-prompt-templates-and-at-files/)) |
| **2단계: 보안 가드 & MCP 연결** | 1주 | 전역 보안 Extension + `mcp.json` (`exposure: "codemode"`) | 전역 `~/.pi/agent/extensions/`에 `.env` 차단 + 9대 위험 명령(`--guard-mode audit`→`enforce`) + `tool_result` 시크릿 마스킹 배치, 사내 DB/CLI를 읽기 전용 Codemode MCP로 연결 ([PI-17](../../../examples/pi/17-project-trust-boundary-matrix/), [PI-21](../../../examples/pi/21-mcp-sqlite-and-cli-wrapper-codemode/), [PI-28](../../../examples/pi/28-extension-danger-rules-and-testing/)) |
| **3단계: 플랫폼화 & 자동화** | 2~4주 | Virtual Model, Pi Package, `--mode rpc`, DIY 워커 풀 | 비용·품질 최적화 가상 모델 라우터 도입, 팀 리소스를 Pi Package(`@company/pi-kit`)로 사내 레지스트리 배포, CI/IDE에 `--mode rpc`·병렬 읽기 전용 워커·HTML 리포트 통합 ([PI-16](../../../examples/pi/16-virtual-model-router/), [PI-30](../../../examples/pi/30-package-install-lifecycle-and-filtering/), [PI-31](../../../examples/pi/31-rpc-bidirectional-control-and-steer/), [PI-32](../../../examples/pi/32-diy-subagent-worker-pool/), [PI-34](../../../examples/pi/34-combined-incident-and-ci-platform/)) |

### Pi가 가장 빛나는 5가지 시나리오 vs 도입 전 확인할 3가지 트레이드오프

**Pi가 압도적으로 유리한 5가지 시나리오**
1. **폐쇄망 · 사내 게이트웨이 · 경량 CI 환경**: 단일 바이너리 + 내장 `typebox`/런타임 + `PI_OFFLINE=1` + 데몬 없음으로 1초 내 기동.
2. **대형 사내 MCP 생태계(도구 20~100+)**: QuickJS `codemode` + 4종 `exposure`로 스키마를 ~5.4 KB 상수 유지하고 다중 서버를 1턴에 병렬 조인.
3. **엄격한 보안·감사·규제 요구사항**: TypeScript로 `.env`·경로 감옥·9대 위험 규칙·재귀 시크릿 마스킹을 직접 코딩하고 `node --test`로 100% 회귀 검증.
4. **자체 IDE 확장·웹 대시보드·오케스트레이터 개발**: `--mode rpc` 양방향 JSONL + `extension_ui_request`/`response` + TypeScript SDK로 완벽히 임베딩.
5. **멀티 모델 비용 최적화**: `pi.registerVirtualModel()`로 프롬프트 캐시를 깨지 않는 sticky/phased 동적 모델 라우팅 구현.

**도입 전 팀이 인지해야 할 3가지 트레이드오프**
1. **배터리 미포함**: 서브에이전트, 플랜 모드, 린트·포맷 훅, VCS 브랜치 보호 등은 코어에 없으므로 팀이 직접 확장으로 조립하거나 Pi Package를 설치해야 합니다.
2. **선언적 권한 DSL 대신 코드 기반 정책**: OpenCode v2의 `permissions` 배열처럼 JSON만으로 복잡한 명령 규칙을 선언하기보다 TypeScript `tool_call` 확장으로 구현하는 구조입니다.
3. **Project Trust ≠ OS Sandbox**: `--no-approve`는 프로젝트 리소스 로딩을 차단할 뿐 OS 프로세스 격리가 아니므로, 미신뢰 코드 실행은 반드시 컨테이너/VM과 결합해야 합니다.

---

## 다음 단계

- [1장: 설정, 모델, 가상 모델 라우터와 Project Trust](01-settings-models-and-trust.md) — 전역 vs 프로젝트 우선순위, `APPEND_SYSTEM.md` 대체 함정, `registerVirtualModel`, 8개 리소스 Trust 경계 매트릭스
- [2장: 프롬프트 템플릿, `@file`과 도메인 스킬 팩](02-prompts-and-skills.md) — 템플릿 치환·중첩 폴더·`registerFlag` 파싱 함정, 점진적 공개 스킬 설계
- [3장: MCP 4종 노출 전략과 QuickJS Codemode 심층](03-mcp-and-codemode.md) — 52.5% 페이로드 절감 실측, Streamable HTTP 복구, 듀얼 MCP 교차 조인
- [4장: TypeScript Extensions, TUI와 Pi Packages](04-extensions-and-packages.md) — `ExtensionAPI` 전체 이벤트, 내장 도구 오버라이드, 컴팩션, 9대 위험 규칙 200+ 테스트, 패키지 필터링
- [5장: 양방향 RPC 자동화, DIY 서브에이전트와 문제 해결](05-automation-and-troubleshooting.md) — `--mode rpc` 제어 루프, 7계층 캡스톤, 증상별 트러블슈팅 사전
