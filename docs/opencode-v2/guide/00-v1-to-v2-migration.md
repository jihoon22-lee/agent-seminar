# 0. OpenCode v1 → v2 마이그레이션 가이드

이 문서는 OpenCode v1(`1.19.5`)에서 OpenCode v2(`2.6.7`)로 넘어갈 때 달라지는 아키텍처, 설정·도구·서버·플러그인의 파괴적 변경(Breaking Changes), 실무에서 가장 먼저 밟기 쉬운 조용한 함정 3가지, 3단계 전환 절차, 그리고 실제 코드 포팅 사례를 한 권의 교과서처럼 정리한 가이드입니다.
모든 동작과 오류 메시지는 **opencode v2.6.7** 바이너리에서 직접 실행해 확인했습니다.

관련 예제: [V2-01 v1→v2 설정 정규화 비교](../../../examples/opencode-v2/01-migration-v1-to-v2/) · [V2-07 Plugin.define `.env` 가드](../../../examples/opencode-v2/07-plugin-define-guard/) · [V2-24 MCP `disabled`·Resources·Prompts](../../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/) · [V2-31 v1→v2 5-in-1 플러그인 포팅](../../../examples/opencode-v2/31-plugin-v1-to-v2-porting/) · [V2-32 같은 업무, 3가지 확장 비교](../../../examples/opencode-v2/32-combined-three-ways/)

---

## 아키텍처의 근본적 전환: 단일 프로세스 → 공유 백그라운드 서비스

OpenCode v1(`1.19.5`)은 터미널에서 `opencode`를 실행할 때마다 독립 런타임 프로세스가 새로 뜨는 단발 CLI 도구였습니다. 터미널을 세 개 열면 MCP 서버 프로세스도 세 벌이 떴고, 설정이나 스킬·플러그인을 고칠 때마다 프로세스를 끄고 다시 켜야 했습니다.

OpenCode v2(`2.6.7`)는 **사용자 계정당 하나의 공유 백그라운드 서비스(`opencode service` / `opencode serve`)**를 중심으로 전면 재설계되었습니다. 클라이언트와 서버가 분리되면서 터미널·웹·앱·IDE·자동화 스크립트가 모두 하나의 서버 상태, 세션 DB, MCP 커넥션 풀을 공유합니다.

```text
  [ TUI ]   [ opencode mini ]   [ opencode run ]   [ opencode api ]
  [ 브라우저 (opencode pair) ]  [ IDE (opencode acp) ]  [ 원격 (opencode machine) ]
        │           │                  │                     │
        └───────────┴──────────────────┼─────────────────────┘
                                       ▼  HTTP Basic Auth + REST/SSE (/api/*)
            ┌──────────────────────────────────────────────────────┐
            │    OpenCode v2 공유 백그라운드 서비스 (opencode serve) │
            │  · 프로젝트별 설정 감시 & 실시간 핫리로드 (inotify)    │
            │  · 세션 DB + Worktree 관리 + 비동기 Subagent 스케줄러 │
            │  · MCP 커넥션 풀링 & 탄력적 재연결 + Code Mode 런타임 │
            │  · 내장 @opencode/plugin 호스트 (26개 ctx 네임스페이스)│
            └──────────────────────────────────────────────────────┘
```

이 구조 덕분에 실무에서 네 가지가 크게 바뀝니다.

1. **멀티 클라이언트 동시 작업**: 터미널에서 시작한 세션을 브라우저(`opencode pair`)나 REST 호출(`opencode api`), 다른 터미널(`opencode run --session <id>`)에서 그대로 이어받을 수 있습니다.
2. **실시간 핫리로드(Live Hot-Reload)**: 서버가 설정 파일(`opencode.jsonc`), `.opencode/skills/`, `.opencode/agents/`, `.opencode/commands/`, `.opencode/plugins/`를 파일 감시(inotify)해 세션을 끊지 않고 다음 턴에 바로 반영합니다. 수동 갱신이 필요할 때는 `opencode reload` 또는 TUI `/reload`를 씁니다.
3. **격리가 필요할 때는 명시적으로 `--standalone`**: 자동화 테스트(`check.py`), CI 파이프라인, 개인 설정과 섞이면 안 되는 데모에서는 `--standalone` 플래그로 일회용 프라이빗 서버를 띄웁니다.
4. **런타임 내장 `@opencode/plugin`**: v1에서는 `.opencode/`가 있는 폴더에서 처음 실행할 때마다 npm에서 `@opencode-ai/plugin`을 내려받으려 했고, 인터넷이 막힌 환경에서는 시작할 때마다 70~130초씩 멈췄습니다. v2는 `@opencode/plugin`이 바이너리에 내장되어 **설치 지연 0초**로 폐쇄망에서도 즉시 기동합니다.

---

## v2 에이전트 루프와 네 가지 확장 레이어

v1의 세 가지 확장(스킬·MCP·플러그인)에 v2에서는 선언적 **정책 배열(`permissions` / `policies`)**과 **Code Mode MCP**가 결합해 역할 경계가 더욱 선명해졌습니다.

| 확장 레이어 | 루프의 어디에 개입하나 | 모델이 선택하나 | 컨텍스트 비용 | 타 하네스 이식성 | 대표 용도 |
|---|---|---|---|---|---|
| **Policy (`permissions` / `policies`)** | 도구 실행·스킬 노출 전 평가 | 아니오 (선언적 강제) | 0 (전면 `deny` 도구는 스키마에서도 제거) | opencode 전용 | 명령/경로 차단, 읽기 전용 에이전트 |
| **Skill (`SKILL.md`)** | 모델이 지식을 읽는 단계 | 예 (`description` 보고 판단) | 평소엔 `id`/`name`/`description`만 | 높음 (`.agents/skills/` 공용) | 리뷰 기준, ADR 양식, 로그 분석 절차 |
| **MCP (`mcp.servers`)** | 외부 시스템 도구·리소스 실행 | 예 (`execute` JS 코드 호출) | **Code Mode: 도구 수 증가 0** (`V2-32` 실측) | 최고 (표준 JSON-RPC) | 티켓 DB, 사내 API, CLI 래퍼, 원격 서버 |
| **Plugin (`Plugin.define`)** | 도구·권한·셸·세션 전후 훅 | 아니오 (항상 실행) | 훅은 0 (직접 노출 커스텀 도구만 추가) | opencode 전용 | `.env` 차단, 출력 마스킹, 감사 로그, VCS 가드 |

> **선택 기준 한 줄 요약**: 같은 "릴리스 티켓 검증" 기능을 세 방식으로 구현·비교한 [V2-32](../../../examples/opencode-v2/32-combined-three-ways/)를 보면, **팀 절차·체크리스트는 Skill**, **다수 도구 배치 조합·외부 시스템 연동은 Code Mode MCP**, **항상 실행되어야 하는 보안·감사·저지연 인프로세스 도구는 Plugin**이 가장 적합합니다. `shell`을 전면 차단한 환경에서는 스크립트 스킬이 돌 수 없으므로 MCP나 Plugin Tool을 선택해야 합니다.

---

## CLI 설정과 서버 설정의 분리: `cli.json` vs `opencode.jsonc`

v1에서는 모델·권한·MCP 설정과 터미널 UI(테마, 키바인딩) 설정이 `opencode.json` 한 파일에 섞여 있었습니다. v2는 공유 서버 아키텍처에 맞춰 두 설정을 분리했습니다.

| 파일 | 기본 위치 | 담당 범위 | 공유 여부 |
|---|---|---|---|
| **`opencode.jsonc`** (또는 `.json`) | `~/.config/opencode/opencode.jsonc`, `<프로젝트>/opencode.jsonc`, `.opencode/opencode.jsonc` | 모델/프로바이더, `permissions`, `policies`, `mcp.servers`, `plugins`, 에이전트/명령 | 서버가 로드 — 모든 클라이언트(TUI·웹·API·`run`)에 공통 적용 |
| **`cli.json`** | `~/.config/opencode/cli.json` | 터미널 TUI 테마, 키바인딩, 입력 표시 옵션, CLI 전용 플러그인 | 로컬 CLI 클라이언트 전용 — 원격/웹 클라이언트에 영향 없음 |

`opencode.jsonc`는 JSONC(주석 `//`, `/* */` 및 끝 쉼표)를 공식 지원하므로 팀 정책 파일에 규칙 이유를 주석으로 남기기 좋아졌습니다.

---

## v1(`1.19.5`) vs v2(`2.6.7`) 호환성 및 파괴적 변경 총정리

### 1. 설정·확장 호환성 매트릭스

| 영역 | v1 (`1.19.5`) | v2 (`2.6.7`) | 호환 여부 |
|---|---|---|---|
| 파일시스템 스킬 (`.opencode/skills/*/SKILL.md`) | 동작 | 그대로 동작 + `.agents/skills/` 공용 지원 + 핫리로드 | **호환** (수정 불필요) |
| 권한 설정 (`permission`) | `"permission": { "bash": { "*": "ask" } }` | `"permissions": [{ "action": "shell", "resource": "*", "effect": "ask" }]` | **자동 정규화** (`V2-01`) |
| MCP 서버 맵 (`mcp`) | `"mcp": { "glossary": { ... } }` | `"mcp": { "servers": { "glossary": { ... } } }` | **자동 정규화** (`V2-01`) |
| MCP 서버 비활성화 키 | `"enabled": false` | **`"disabled": true`** (`"enabled": false`는 v2 스키마에서 무시됨!) | **수정 필수** (`V2-24`) |
| 플러그인 설정 키 | `"plugin": [...]` | `"plugins": ["pkg", { "package": "./dir", "options": {...} }]` | **수정 필수** (`V2-30`) |
| **플러그인 코드 API** | `@opencode-ai/plugin` 함수 export | **`@opencode/plugin` 내장 + `export default Plugin.define({ id, setup(ctx) })`** | **완전 비호환 (재작성 필수)** |
| **SDK 클라이언트** | `@opencode-ai/sdk` | **`@opencode/client`** (REST + SSE + OpenAPI 3.1.0) | **재작성 필요** |

### 2. 도구 이름과 주요 인자(Input Schema) 변경

프롬프트, `permissions` 규칙, 플러그인 훅, 자동화 테스트에서 가장 먼저 고쳐야 할 목록입니다.

| 대상 | v1 (`1.19.5`) | v2 (`2.6.7`) | 주의사항 |
|---|---|---|---|
| 셸 실행 도구 | `bash` | **`shell`** | 플러그인에서 `event.tool === "bash"`를 그대로 두면 셸 가드가 완전히 우회됨 |
| 서브에이전트 위임 도구 | `task` (`subagent_type`, `description`, `prompt`) | **`subagent`** (`agent`, `description`, `prompt`, 선택 `sessionID`, `model`) | 동기 블로킹 → **비동기 백그라운드 위임**으로 변경 (`V2-18`) |
| 파일 도구 경로 인자 (`read`/`write`/`edit`) | `filePath` | **`path`** | 포팅 과도기에는 `input.path ?? input.filePath`로 방어적 처리 권장 (`V2-07`, `V2-31`) |
| `edit` 치환 인자 | `oldString`, `newString` | `oldString`, `newString` (동일) | 경로 키만 `filePath` → `path`로 변경 |
| 스킬 호출 도구 인자 | `skill({ name: "..." })` | **`skill({ id: "..." })`** | `<available_skills>`에서도 `<location>` 제거되고 `<id>` 추가 (`V2-19`, `V2-20`) |
| MCP 도구 노출 방식 | 개별 도구 `<서버>_<도구>` 직접 노출 | 기본 **Code Mode (`execute` 도구)** + `tools.<서버>.<도구>(args)` | 직접 호출 시 `<tool-repair>` 자동 복구, 서버별 `"codemode": false`로 Direct Mode 선택 가능 |
| MCP 리소스 도구 | 최상위 `list_mcp_resources`, `read_mcp_resource` | Code Mode 내부 **`tools.opencode.list_mcp_resources`**, **`read_mcp_resource`** | `V2-24` 실증 |

### 3. CLI 및 서버 HTTP API 변경

| 항목 | v1 (`1.19.5`) | v2 (`2.6.7`) |
|---|---|---|
| 서버 API 경로 | `/session`, `/config`, `/command` 등 루트 직속 | 반드시 **`/api/*` 접두사** (`/api/info`, `/api/session`, `/api/command`, `/api/skill`) — 접두사 없으면 웹 UI(SPA) `<!doctype html>` 200 반환 (`V2-16`) |
| 서버 기본 인증 | 설정에 따라 무인증 기동 가능 | 기본 **HTTP Basic Auth (`opencode:<password>`)** 강제, 미지정 시 시작마다 랜덤 토큰 생성 (`V2-16`) |
| API 명세 | 비표준/제한적 | **`GET /openapi.json`** (OpenAPI 3.1.0 정식 제공) + `opencode api` CLI 내장 |
| `opencode debug skill` | 존재 | **제거됨** (`debug`는 `agents`, `config`, `heap-dump`, `paths` 4종만 존재) → `ctx.skill.list()` 또는 `GET /api/skill` 사용 |
| `opencode debug paths` | 로컬 경로 출력 | **`--standalone` 플래그 거부** — 반드시 `--standalone` 없이 실행 (`V2-15`) |
| `opencode run --command` | `--command <이름> <인자>` 지원 | **제거됨** → TUI `/<이름>`, `POST /api/session/{id}/command`, 플러그인 `ctx.session.command()` 사용 (`V2-21`, `V2-24`) |
| `--log-level` 대소문자 | 대문자(`ERROR`, `DEBUG`) 허용 | **소문자만 허용** (`all\|trace\|debug\|info\|warn\|warning\|error\|fatal\|none`) |
| `{file:...}` 누락 파일 | `Configuration is invalid`로 시작 거부 | 크래시 없이 빈 문자열 `""`로 치환 (`V2-15`) |

---

## 마이그레이션 3대 조용한 함정 (실측 경고)

아래 세 가지는 문법 오류로 프로세스가 멈추지 않고 **조용히 통과(fail-open 또는 무음 무시)**해 운영 사고로 이어지기 가장 쉬운 함정입니다. 모두 `opencode v2.6.7`에서 직접 재현해 검증했습니다.

### 함정 1: 레거시 v1 보안 플러그인의 조용한 Fail-Open (`V2-31`)

v1 스타일(`.opencode/plugins/env-guard.js`에서 `export const EnvGuard = async (...) => ({ ... })`)을 수정하지 않고 v2 프로젝트에 그대로 두면, `opencode run`은 **종료 코드 `0`으로 그대로 실행**됩니다. 일반 실행 화면에는 오류가 보이지 않으며, `--print-logs --log-level warn`을 켜야 아래 경고가 보입니다.

```text
WARN PluginModule.LoadError: Plugin must export a default definition with an id and an effect or setup function.
     (cause: SchemaError(Missing key at ["default"]))
```

결국 `.env` 차단이나 위험 명령 차단 같은 보안 플러그인이 **한 줄도 로드되지 않은 채(fail-open)** 에이전트가 비밀 파일을 읽어 버립니다. [V2-31](../../../examples/opencode-v2/31-plugin-v1-to-v2-porting/)의 Part 2가 이 현상을 그대로 재현합니다.

- **대응**: 마이그레이션 시 모든 플러그인에 기동 마커 로그(`logs/*.jsonl`의 `event: "loaded"`)를 남기고, CI에서 `check.py`로 차단 동작과 기동 마커를 함께 검증하세요.

### 함정 2: MCP `"enabled": false` 무음 무시 (`V2-24`)

v1에서는 쓰지 않는 MCP 서버를 끌 때 `"enabled": false`를 썼습니다. v2 네이티브 형식인 `mcp.servers.<name>` 안에 `"enabled": false`를 그대로 옮기면 **오류도 경고도 없이 무시되어 서버가 계속 연결(`connected`)**됩니다.

```jsonc
// ❌ 잘못된 v2 설정 — v2.6.7이 enabled: false를 무시하고 서버를 기동한다!
"mcp": { "servers": { "legacy_off": { "type": "local", "command": [...], "enabled": false } } }

// ✅ 올바른 v2 설정 — 자식 프로세스 자체가 기동되지 않으며 status: "disabled"
"mcp": { "servers": { "legacy_off": { "type": "local", "command": [...], "disabled": true } } }
```

### 함정 3: `ctx.shell.hook("env")` 무음 미발화 (`V2-31`)

v1의 `"shell.env"` 훅을 이름만 보고 `ctx.shell.hook("env", ...)`로 옮기면, 등록 시점에는 **예외를 던지지 않지만 실제 셸 실행 시 한 번도 호출되지 않습니다.** 셸 환경 변수 주입은 반드시 **`ctx.shell.hook("create.before", ...)`**를 사용해야 합니다.

```ts
// ❌ v2.6.7에서 예외 없이 등록되지만 셸 실행 시 발화하지 않음
await ctx.shell.hook("env", (ev: any) => { ev.env.TEAM_TRACE_ID = "never-runs"; });

// ✅ v2.6.7 실증: command, cwd, timeout, shell, env 모두 제어 가능
await ctx.shell.hook("create.before", (ev) => {
  ev.env = { ...(ev.env || {}), TEAM_TRACE_ID: "v2-ported-trace" };
});
```

추가로, `execute.after`에서 모델에게 돌아가는 도구 출력을 마스킹할 때 v1처럼 `output.output`만 바꾸면 모델은 여전히 원본을 받습니다. v2에서는 반드시 **`ev.result.content[].text`** 배열을 순회해 치환하고 `ev.result.output`도 함께 처리해야 합니다([V2-12](../../../examples/opencode-v2/12-plugin-output-redaction/), [V2-31](../../../examples/opencode-v2/31-plugin-v1-to-v2-porting/)).

---

## 3단계 실전 마이그레이션 계획

팀 저장소를 안전하게 v2로 옮길 때는 한 번에 전부 고치지 말고 아래 3단계를 순서대로 밟으세요.

### 1단계: 인벤토리 감사와 설정 정규화 검증 (15~30분)

1. 프로젝트 루트에서 `opencode --standalone debug config`를 실행해 v1 `opencode.json`이 어떤 계층(`directory`, `document`)으로 정규화되는지 확인합니다.
2. `opencode --standalone debug agents`로 `build`·`plan` 및 커스텀 에이전트의 최종 `permissions` 배열을 점검합니다. 특히 v2에서는 `external_directory`가 기본 허용되므로 외부 경로 차단이 필요하면 명시적 `deny`를 추가합니다.
3. `.opencode/skills/`와 `.agents/skills/`의 중복 이름을 정리하고, `SKILL.md` 본문에 `bash` 도구명이나 `skill({ name: ... })` 같은 v1 표현이 하드코딩되어 있으면 `shell`과 `skill({ id: ... })`로 업데이트합니다.

### 2단계: 설정 파일 현대화와 MCP 점검 (30분)

1. `opencode.json`을 `opencode.jsonc`로 옮기고 `"permission"` → `"permissions"` 배열, `"mcp"` → `"mcp.servers"`로 명시적 전환합니다.
2. 모든 `"enabled": false`를 **`"disabled": true`**로 일괄 치환합니다.
3. 원격 HTTP MCP 서버가 고정 Bearer 토큰을 쓰면 `"oauth": false`를 명시하고, 직접 작성한 HTTP 서버는 `GET → 405`, `DELETE → 204`를 깔끔하게 응답하도록 점검합니다([V2-06](../../../examples/opencode-v2/06-mcp-remote-reconnect/)).
4. TUI 전용 키바인딩·테마 설정은 `~/.config/opencode/cli.json`으로 분리합니다.

### 3단계: 플러그인 포팅과 결정적 회귀 테스트 (1~2시간)

1. `.opencode/plugins/`의 모든 JS/TS 파일을 `import { Plugin } from "@opencode/plugin"` + `export default Plugin.define({ id, async setup(ctx) { ... } })`로 재작성합니다.
2. `opencode.jsonc`에서 옵션을 넘겨야 하는 플러그인은 `.opencode/plugins/` 바깥(예: `./plugins/danger-guard`)에 `package.json` 디렉터리로 두고 `"plugins": [{ "package": "./plugins/danger-guard", "options": {...} }]`로 등록합니다([V2-30](../../../examples/opencode-v2/30-plugin-dangerous-commands-and-options/)).
3. `--print-logs --log-level warn`으로 `PluginModule.LoadError`가 0건인지 확인하고, 차단/마스킹/감사 로그를 검증하는 자동 테스트(예: `check.py`)를 CI에 연결합니다.

---

## Before / After 실전 포팅 워크스루

### 사례 1: 설정 파일 정규화 (`V2-01`)

[V2-01](../../../examples/opencode-v2/01-migration-v1-to-v2/)은 같은 의도의 v1 설정과 v2 설정을 나란히 두고 `opencode --standalone debug config`의 정규화 결과를 비교합니다.

```json
// Before: v1-style/opencode.json
{
  "$schema": "https://opencode.ai/config.json",
  "permission": {
    "bash": { "*": "ask", "git status*": "allow", "rm -rf *": "deny" }
  },
  "mcp": {
    "glossary": { "type": "local", "command": ["python3", "server.py"] }
  }
}
```

```jsonc
// After: v2-style/opencode.jsonc (주석 지원, 정규화 결과와 1:1 일치)
{
  // OpenCode v2 권장 형식
  "$schema": "https://opencode.ai/config.json",
  "permissions": [
    { "action": "shell", "resource": "*", "effect": "ask" },
    { "action": "shell", "resource": "git status*", "effect": "allow" },
    { "action": "shell", "resource": "rm -rf *", "effect": "deny" }
  ],
  "mcp": {
    "servers": {
      "glossary": { "type": "local", "command": ["python3", "server.py"] }
    }
  }
}
```

두 폴더에서 `opencode --standalone debug config`를 실행하면 v1 파일도 내부적으로 `permissions` 배열(`action: "shell"`)과 `mcp.servers.glossary`로 자동 변환됩니다. 실제 `debug config`의 프로젝트 소스 항목은 다음과 같은 구조로 출력됩니다.

```json
{
  "directory": ".../01-migration-v1-to-v2/v1-style",
  "path": ".../01-migration-v1-to-v2/v1-style/opencode.json",
  "document": {
    "permissions": [
      { "action": "shell", "resource": "*", "effect": "ask" },
      { "action": "shell", "resource": "git status*", "effect": "allow" },
      { "action": "shell", "resource": "rm -rf *", "effect": "deny" }
    ],
    "mcp": {
      "servers": {
        "glossary": {
          "type": "local",
          "command": ["python3", "-c", "import sys; sys.stdin.read()"]
        }
      }
    }
  }
}
```

자동 정규화 덕분에 1단계 전환 시 기존 설정 파일이 즉시 깨지지는 않습니다. 단, 새로 작성하거나 유지보수할 때는 주석과 `disabled: true`, `plugins[].options` 등 v2 네이티브 기능을 온전히 쓸 수 있는 v2 형식으로 정리하는 것이 안전합니다.

### 사례 2: 5-in-1 팀 보안 플러그인 포팅 (`V2-31`)

[V2-31](../../../examples/opencode-v2/31-plugin-v1-to-v2-porting/)은 실무에서 가장 흔한 5가지 책임(`.env` 차단, 출력 시크릿 마스킹, 동적 권한 거부, 셸 환경 변수 주입, 감사 로그)을 한 파일에서 옮기는 1:1 치트시트를 제공합니다.

| 책임 | Before (`v1-legacy-reference.js`) | After (`v2-ported.ts`) |
|---|---|---|
| 진입점·경로 | `export const Guard = async ({ directory }) => ({ ... })` | `export default Plugin.define({ id: "team-v2-guard", async setup(ctx) { ctx.location.directory } })` |
| `.env` 차단 | `"tool.execute.before": (in, out)` — `in.tool === "bash"`, `out.args.filePath` | `await ctx.tool.hook("execute.before", ev)` — `ev.tool === "shell"`, `ev.input.path ?? ev.input.filePath` |
| 출력 시크릿 마스킹 | `"tool.execute.after"` — `out.output = redact(out.output)` | `await ctx.tool.hook("execute.after", ev)` — `ev.result.content[].text` 순회 치환 + `ev.result.output` |
| 동적 권한 `deny` | `"permission.ask"` (v1에서 미발화) | `await ctx.permission.hook("evaluate", ev => { if (...) ev.effect = "deny" })` (`ev.resources[]` AST 배열) |
| 셸 환경 변수 주입 | `"shell.env": (_in, out) => { out.env.X = ... }` | `await ctx.shell.hook("create.before", ev => { ev.env = { ...ev.env, X: ... } })` |

```ts
// After 핵심 발췌 (examples/opencode-v2/31-plugin-v1-to-v2-porting/.opencode/plugins/v2-ported.ts)
import { Plugin } from "@opencode/plugin";

export default Plugin.define({
  id: "team-v2-ported-guard",
  async setup(ctx) {
    await ctx.tool.hook("execute.before", (ev: any) => {
      const target = String(ev.input?.path ?? ev.input?.filePath ?? "");
      if (["read", "write", "edit"].includes(ev.tool) && /\.env(?!\.example)/.test(target)) {
        throw new Error("[v2-guard] .env 접근 차단 — .env.example을 참조하세요.");
      }
    });

    await ctx.permission.hook("evaluate", (ev: any) => {
      const cmds = (ev.resources ?? []).map(String);
      if (ev.action === "shell" && cmds.some((c) => /git\s+push\b.*--force/i.test(c))) {
        ev.effect = "deny";
      }
    });

    await ctx.shell.hook("create.before", (ev: any) => {
      ev.env = { ...(ev.env ?? {}), TEAM_TRACE_ID: "v2-ported-trace" };
    });

    await ctx.tool.hook("execute.after", (ev: any) => {
      for (const part of ev.result?.content ?? []) {
        if (typeof part?.text === "string") {
          part.text = part.text.replace(/sk-live-[A-Za-z0-9]{8,}/g, "[REDACTED-API-KEY]");
        }
      }
    });
  },
});
```

---

## OpenCode v2 생태계 개요

v2는 단일 CLI 도구를 넘어 플랫폼 생태계로 확장되었습니다. 팀의 통합 목적에 따라 아래 공식 구성 요소를 선택해 조합할 수 있습니다.

- **`@opencode/client` (구 `@opencode-ai/sdk` 대체)**: `opencode serve`의 OpenAPI 3.1.0(`/openapi.json`) 기반 타입 안전 TypeScript 클라이언트. 세션 생성, 프롬프트 전송, SSE 이벤트 스트림 구독, 권한 승인 응답을 코드에서 제어합니다.
- **Effect 기반 서버·플러그인 아키텍처**: v2 코어와 `@opencode/plugin`은 Effect 생태계(스키마 검증 `SchemaError`, 구조적 동시성, 리소스 수명주기) 위에 설계되었습니다. `Plugin.define`은 `setup(ctx)` 함수뿐 아니라 Effect 레이어 정의도 지원합니다.
- **Cloudflare Durable Objects 원격 런타임 SDK**: 로컬 머신 대신 엣지/클라우드 샌드박스(Durable Objects)에서 세션별 격리 에이전트 인스턴스를 구동하고 HTTP/WebSocket으로 붙는 서버리스 배포 토폴로지를 지원합니다.
- **CLI 전용 플러그인 (`cli.json`)**: 서버에 로드되는 `opencode.jsonc` 플러그인과 별개로, 터미널 TUI 화면·단축키·로컬 명령 경험을 확장하는 클라이언트 플러그인을 `cli.json`에 등록합니다.
- **플러그인 RPC (`ctx.rpc`)**: 서버 플러그인이 타입 안전 RPC 핸들러를 등록해 다른 플러그인이나 클라이언트에서 직접 호출할 수 있게 합니다([4. 플러그인](04-plugins.md)).
- **IDE·원격·브라우저 연동**: `opencode acp`(Agent Client Protocol)로 에디터에 내장하고, `opencode pair`로 브라우저·모바일 앱을 일회용 링크로 페어링하며, `opencode machine`으로 원격 빌드 머신의 워커를 통합 관리합니다.

### 마이그레이션 완료 최종 검증 체크리스트

전환 작업이 끝난 저장소는 PR을 머지하기 전에 아래 다섯 줄을 반드시 확인하세요.

```bash
opencode --standalone debug config                                  # permissions[] · mcp.servers 정규화 확인
opencode --standalone debug agents                                  # 에이전트별 deny 규칙 순서 확인
opencode --standalone --print-logs --log-level warn run --auto "확인" # PluginModule.LoadError 0건 확인
grep -rn '"enabled": false' opencode.json* .opencode/               # v1 MCP 비활성화 잔여 여부 확인
python3 tools/run_checks.py opencode-v2                             # 결정적 자동 회귀 검증 통과 확인
```

다음 장에서는 이 공유 백그라운드 서비스, `opencode serve` HTTP API, 정확한 5계층 설정 우선순위, 세션 수명주기, 그리고 비동기 서브에이전트 격리를 자세히 살펴봅니다. → [1. 공유 서비스, 설정 계층과 정책](01-service-and-config.md)
