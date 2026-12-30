# 4. 플러그인 v2: `Plugin.define`, 26개 `ctx` 네임스페이스와 실전 패턴

이 문서는 OpenCode v2(`2.6.7`)에서 가장 크게 재설계된 플러그인 시스템을 처음부터 끝까지 해부합니다. 런타임 내장 `@opencode/plugin`의 18개 모듈 export와 26개 `ctx` 네임스페이스 전체 레퍼런스, 훅 파이프라인 실행 순서, `ctx.options` 패키지 디렉터리 규약, `V2-07`부터 `V2-34`까지 모든 플러그인·종합 예제 패턴, 그리고 CLI 플러그인·`ctx.rpc`·패키지 자동 업데이트까지 다룹니다.
모든 API 시그니처와 동작은 **opencode v2.6.7** 바이너리에서 직접 프로빙하고 실행해 검증했습니다.

관련 예제: [V2-07 `.env` 가드](../../../examples/opencode-v2/07-plugin-define-guard/) · [V2-08 감사·셸·스토리지](../../../examples/opencode-v2/08-plugin-audit-shell/) · [V2-09 동적 권한·이벤트](../../../examples/opencode-v2/09-plugin-policy-events/) · [V2-10 종합 팀 플랫폼](../../../examples/opencode-v2/10-combined-team-platform/) · [V2-11 커스텀 도구](../../../examples/opencode-v2/11-plugin-custom-tool/) · [V2-12 출력 마스킹](../../../examples/opencode-v2/12-plugin-output-redaction/) · [V2-14 동적 변형](../../../examples/opencode-v2/14-plugin-dynamic-transform/) · [V2-27 VCS 브랜치 가드](../../../examples/opencode-v2/27-plugin-vcs-branch-guard/) · [V2-28 저장 직후 검증·스토리지](../../../examples/opencode-v2/28-plugin-format-on-save-and-storage/) · [V2-29 세션 지시·압축·AI SDK](../../../examples/opencode-v2/29-plugin-session-instructions-and-compaction/) · [V2-30 위험 명령 규칙 표·`ctx.options`](../../../examples/opencode-v2/30-plugin-dangerous-commands-and-options/) · [V2-31 v1→v2 포팅](../../../examples/opencode-v2/31-plugin-v1-to-v2-porting/) · [V2-32 세 방식 비교](../../../examples/opencode-v2/32-combined-three-ways/) · [V2-33 장애 대응 캡스톤](../../../examples/opencode-v2/33-combined-incident-response/) · [V2-34 PR 게이트·워크트리](../../../examples/opencode-v2/34-combined-pr-gate-worktree/)

---

## v1에서 v2 플러그인으로: 두 가지 고질병의 완전 해결

스킬과 MCP는 모델이 고를 때만 동작하지만, 플러그인은 **모델의 판단과 상관없이 조건이 맞으면 항상 실행되는 코드**입니다. OpenCode v2 플러그인은 v1과 의도적으로 비호환인 대신 v1의 가장 괴로웠던 두 가지 운영 장애를 근본적으로 해결했습니다.

1. **`@opencode/plugin` 런타임 내장 (npm 설치 정지 0초)**: v1에서는 `.opencode/`가 있는 폴더에서 시작할 때마다 `@opencode-ai/plugin`을 npm에서 내려받으려다 폐쇄망에서 70~130초씩 멈추고 커스텀 도구가 조용히 사라졌습니다. v2는 `@opencode/plugin`이 opencode 바이너리(Bun 런타임) 안에 내장되어 `node_modules` 없이도 즉시 기동합니다.
2. **단일 진입점 `export default Plugin.define(...)`**: v1에서는 모듈의 모든 export를 플러그인 함수로 호출해 상수 하나만 export해도 파일 전체가 무음 실패했습니다. v2는 오직 `default` export의 `Plugin.define({ id, async setup(ctx) { ... } })`만 로드하므로 보조 상수·함수 모듈 관리가 안전합니다.

```ts
import { Plugin } from "@opencode/plugin";

export default Plugin.define({
  id: "my-v2-plugin",
  async setup(ctx) {
    // ctx.location.directory, ctx.options, ctx.storage 및 26개 네임스페이스 사용
    await ctx.tool.hook("execute.before", (ev) => {
      // 검사·인자 수정·차단(throw new Error(...))
    });
  },
});
```

### `@opencode/plugin` 18개 모듈 Export 전체 목록 (`v2.6.7` 직접 프로브 실증)

`import * as op from "@opencode/plugin"`으로 노출되는 18개 공식 모듈 export입니다.

| 분류 | Export 심볼 | 역할 |
|---|---|---|
| **플러그인 핵심** | `Plugin`, `Location`, `Rpc` | `Plugin.define` 진입점, 워크스페이스 위치 타입, RPC 정의 |
| **에이전트·지식·명령** | `Agent`, `Skill`, `Command`, `Reference`, `Artifact` | 에이전트·스킬(`Skill.Info`)·슬래시 명령·참조·아티팩트 스키마 |
| **도구·외부 연동** | `Mcp`, `WebSearch`, `Integration`, `Connection`, `Credential` | MCP 서버 설정, 웹 검색, OAuth/외부 통합, 자격증명 |
| **모델·인프라** | `Model`, `Provider`, `Vcs`, `Worktree`, `PersistentPty` | 모델·프로바이더, Git/VCS, 워크트리, 영속 PTY 터미널 |

---

## 26개 `ctx` 네임스페이스 완전 레퍼런스 (`v2.6.7` 실증)

`setup(ctx)` 함수에 주입되는 `ctx` 객체의 **26개 네임스페이스 전체**와 실제 프로빙으로 확인한 하위 메서드 목록입니다.

| # | 네임스페이스 | 실증 메서드 / 프로퍼티 (`v2.6.7`) | 실무 용도 및 대표 예제 |
|---|---|---|---|
| 1 | `ctx.agent` | `get`, `list`, `reload`, `transform` | 에이전트 목록 조회·동적 변형 ([V2-14](../../../examples/opencode-v2/14-plugin-dynamic-transform/)) |
| 2 | `ctx.aisdk` | `hook("sdk" \| "language")` | 외부 `aisdk:` 어댑터(`gitlab-ai-provider`, `sap-ai-core` 등) 커스터마이징 ([V2-29](../../../examples/opencode-v2/29-plugin-session-instructions-and-compaction/)) |
| 3 | `ctx.app` | `name`, `version`, `channel` | 실행 중인 opencode 앱 버전·채널 확인 ([V2-14](../../../examples/opencode-v2/14-plugin-dynamic-transform/)) |
| 4 | `ctx.command` | `list`, `reload`, `transform` | 커스텀·MCP 슬래시 명령 조회 및 동적 등록 ([V2-24](../../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/)) |
| 5 | `ctx.credential` | `activate` | 외부 통합 자격증명 활성화 |
| 6 | `ctx.event` | `subscribe` | 서버 전역 이벤트 스트림(세션·메시지·권한) 구독 ([V2-09](../../../examples/opencode-v2/09-plugin-policy-events/)) |
| 7 | `ctx.experimental` | `artifact` (`reload`/`transform`), `automation` (`create`/`delete`/`list`), `generate` (`decisions`/`image`/`text`/`transcription`), `push` (`clear`/`hook`/`send`), `terminal` (`read`) | 실험적 아티팩트·자동화·멀티모달 생성·푸시 알림·터미널 읽기 |
| 8 | `ctx.generate` | `text` | 플러그인 내부에서 보조 텍스트 생성 호출 |
| 9 | `ctx.integration` | `get`, `list`, `reload`, `transform`, `connect` (`external`/`key`), `connection` (`active`/`resolve`/`status`), `oauth` (`connect`/`status`/`complete`/`cancel`), `command` (`connect`/`status`/`cancel`) | 외부 SaaS OAuth 및 API 키 통합 관리 |
| 10 | `ctx.location` | `directory`, `workspaceID`, `project` (`id`, `directory`, `canonical`) | 현재 작업 디렉터리, 프로젝트 ID·정규 경로 ([V2-07](../../../examples/opencode-v2/07-plugin-define-guard/), [V2-34](../../../examples/opencode-v2/34-combined-pr-gate-worktree/)) |
| 11 | `ctx.mcp` | `list`, `reload`, `transform` (`reg.set`/`update`/`remove`) | 동적 MCP 서버 등록·수정·제거 및 연결 상태 조회 ([V2-24](../../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/), [V2-26](../../../examples/opencode-v2/26-mcp-dynamic-plugin-transform/)) |
| 12 | `ctx.model` | `default`, `list`, `reload`, `transform` | 사용 가능 모델 목록 조회 및 기본 모델/레지스트리 제어 |
| 13 | `ctx.options` | 설정 객체 (`Record<string, unknown>`) | `opencode.jsonc` `plugins[].options`로 주입된 프로젝트별 옵션 ([V2-30](../../../examples/opencode-v2/30-plugin-dangerous-commands-and-options/)) |
| 14 | `ctx.permission` | `hook("evaluate")`, `assert`, `get`, `list`, `reply` | 런타임 동적 권한 판정(`event.effect = "deny"`) 및 승인 응답 ([V2-09](../../../examples/opencode-v2/09-plugin-policy-events/), [V2-31](../../../examples/opencode-v2/31-plugin-v1-to-v2-porting/)) |
| 15 | `ctx.plugin` | `list` | 로드된 플러그인 인벤토리 조회 |
| 16 | `ctx.provider` | `get`, `list`, `reload`, `transform` | LLM 프로바이더 목록 조회 및 동적 변형 |
| 17 | `ctx.reference` | `list`, `reload`, `transform` | `@` 참조 리소스 레지스트리 제어 |
| 18 | `ctx.rpc` | `rpc(...)` 함수 | 다른 플러그인·클라이언트가 호출할 타입 안전 RPC 엔드포인트 등록 |
| 19 | `ctx.session` | `hook("prompt"\|"context"\|"compaction"\|"title"\|"generate")`, `instructions.entry` (`put`/`remove`/`list`), `command`, `compact`, `context`, `create`, `form` (`create`/`get`/`list`/`reply`/`cancel`), `generate`, `get`, `interrupt`, `list`, `move`, `prompt`, `remove`, `switchAgent`, `switchModel`, `synthetic`, `update`, `wait` | 세션 제어, 동적 시스템 지시 주입, 압축 훅, 명령 실행 ([V2-24](../../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/), [V2-29](../../../examples/opencode-v2/29-plugin-session-instructions-and-compaction/)) |
| 20 | `ctx.shell` | `hook("create.before")` | 셸 프로세스 생성 직전 `command`/`cwd`/`env`/`timeout`/`shell` 수정 ([V2-08](../../../examples/opencode-v2/08-plugin-audit-shell/), [V2-31](../../../examples/opencode-v2/31-plugin-v1-to-v2-porting/)) |
| 21 | `ctx.skill` | `list`, `reload`, `transform` (`reg.add`/`get`/`list`/`update`/`remove`) | 가상 `skill://` 스킬 주입, 내장 스킬 수정·제거, 인벤토리 조회 ([V2-21](../../../examples/opencode-v2/21-skill-description-and-permissions/), [V2-22](../../../examples/opencode-v2/22-skill-dynamic-transform/)) |
| 22 | `ctx.storage` | `get`, `set`, `remove`, `scan({ prefix, limit? })` | 프로세스 재시작을 넘어 유지되는 플러그인 전용 영속 KV 저장소 ([V2-08](../../../examples/opencode-v2/08-plugin-audit-shell/), [V2-28](../../../examples/opencode-v2/28-plugin-format-on-save-and-storage/)) |
| 23 | `ctx.tool` | `hook("execute.before" \| "execute.after")`, `list`, `reload`, `transform` (`reg.list`/`get`/`namespace`/`add`/`update`/`remove`) | 도구 차단·인자 검사·결과 마스킹·감사 로그·커스텀 도구 등록 ([V2-07](../../../examples/opencode-v2/07-plugin-define-guard/), [V2-11](../../../examples/opencode-v2/11-plugin-custom-tool/), [V2-12](../../../examples/opencode-v2/12-plugin-output-redaction/), [V2-14](../../../examples/opencode-v2/14-plugin-dynamic-transform/)) |
| 24 | `ctx.vcs` | `get`, `branch.list`, `status`, `diff({ mode })`, `base`, `reload`, `transform` | 네이티브 Git/VCS 브랜치·변경 파일·워킹/브랜치 diff 조회 ([V2-27](../../../examples/opencode-v2/27-plugin-vcs-branch-guard/), [V2-34](../../../examples/opencode-v2/34-combined-pr-gate-worktree/)) |
| 25 | `ctx.websearch` | `providers`, `query`, `reload`, `transform` | 웹 검색 프로바이더 조회·실행·레지스트리 제어 |
| 26 | `ctx.worktree` | `create`, `list({ projectID })`, `refresh`, `reload`, `remove`, `transform` | Git worktree 생성·조회·갱신·제거 프로그래밍 제어 ([V2-34](../../../examples/opencode-v2/34-combined-pr-gate-worktree/)) |

---

## 훅 실행 파이프라인 순서와 이벤트 페이로드

도구 호출 1회가 실행될 때 플러그인 훅은 아래 순서로 실행됩니다.

```text
  [1] ctx.tool.hook("execute.before")
       │  인자 검사·수정, throw new Error(...)로 즉시 차단 (--auto에서도 차단!)
       ▼
  [2] ctx.permission.hook("evaluate")
       │  정적 permissions 평가 후 동적 override (event.effect = "deny" | "allow" | "ask")
       │  ★ shell 파이프라인("a && b | c")은 AST 분해되어 event.resources[] 배열로 전달
       ▼
  [3] ctx.shell.hook("create.before")          (shell 도구 실행 시에만 발화)
       │  ev.env, ev.command, ev.cwd, ev.timeout 수정·주입
       ▼
  [4] 실제 도구 실행
       │  ★ Code Mode(execute) 내부의 tools.<서버>.<도구>() 호출도
       │    내부 도구 단위(ev.codemode === true)로 [1][2][4][5] 파이프라인을 동일하게 통과!
       ▼
  [5] ctx.tool.hook("execute.after")
          ev.result.content[].text 변조(시크릿 마스킹·린트 피드백 주입), JSONL 감사 기록
          ★ 절대 throw 금지 (이미 실행·저장이 끝난 뒤이므로 예외는 try/catch로 격리)
```

### 주요 내장 도구의 `event.input` 키 (`v2.6.7` 실증)

| 도구 (`event.tool`) | 주요 `event.input` 키 | 비고 |
|---|---|---|
| `read` | `path` | v1의 `filePath`에서 변경 (과도기에는 `input.path ?? input.filePath`) |
| `write` | `path`, `content` | 경로 범위 가드 시 `path.relative()` 필수 (`..` 탈출 차단) |
| `edit` | `path`, `oldString`, `newString` | `oldString`/`newString` camelCase 유지 |
| `shell` | `command`, `description` | v1의 `bash`에서 변경 |
| `skill` | `id` | v1의 `name`에서 변경 |
| `subagent` | `agent`, `description`, `prompt`, `sessionID?`, `model?` | v1의 `task`에서 변경 |
| `execute` | `code` | MCP Code Mode JS 코드 블록 (내부 MCP 호출은 개별 `서버_도구` 이름으로 별도 훅 발화) |

- **오류 메시지는 모델의 행동 지침**: `execute.before`에서 `throw new Error(...)`를 던지면 그 문장이 모델의 다음 행동을 결정합니다. "왜 차단되었는지 + 대신 무엇을 해야 하는지"(예: `".env 접근 금지 — .env.example을 사용하세요"`, `"main 브랜치 수정 금지 — git switch -c feature/<이름>으로 전환하세요"`)를 함께 적으세요.
- **차단 로그는 `execute.before`에서 기록**: `execute.before`에서 `throw`하면 `execute.after`는 호출되지 않습니다. 차단 이벤트도 감사 추적에 남기려면 `throw` 직전에 직접 기록하세요.

---

## 플러그인 로드 방식과 `ctx.options` 패키지 디렉터리 규칙 (`V2-30`)

v2 플러그인을 프로젝트에 붙이는 방법은 두 가지입니다.

1. **자동 발견(옵션 없음)**: `.opencode/plugins/<이름>.ts` (또는 `.js`)에 두면 설정 없이 자동 로드됩니다. 파일 이름 순(`01-...`, `02-...`)으로 로드됩니다.
2. **설정 명시(`ctx.options` 주입 가능)**: `opencode.jsonc`의 `"plugins"` 배열에 패키지 이름이나 **로컬 패키지 디렉터리**를 선언합니다.

```jsonc
// opencode.jsonc (V2-30 실증)
{
  "plugins": [
    {
      "package": "./plugins/danger-guard",   // ★ 반드시 package.json이 있는 디렉터리!
      "options": {
        "mode": "enforce",                   // "audit"로 먼저 수집 후 "enforce"로 전환 가능
        "allowForceWithLease": true,
        "extraRules": [
          {
            "id": "docker-prune-all",
            "pattern": "\\bdocker\\s+system\\s+prune\\b[^;&|\\n]*\\s(?:--all\\b|-[a-z]*a[a-z]*\\b)",
            "message": "docker system prune -a 는 차단됩니다."
          }
        ]
      }
    }
  ]
}
```

### `ctx.options` 4대 실측 함정 (`V2-30`)

1. **단일 `.ts` 파일 경로는 조용히 건너뜁니다**: `"package": "./plugins/danger-guard/index.ts"`처럼 파일을 가리키면 `--print-logs --log-level warn`에 `configured plugin path must be a directory` 경고가 뜨고 **로드되지 않습니다.** 반드시 `"type": "module"`, `"main": "./index.ts"`가 든 `package.json` 폴더 경로를 지정하세요.
2. **튜플·맵 문법 거부**: `["./plugins/danger-guard", opts]`나 `{ "id": opts }` 형식은 `skipped malformed recognized value`로 빈 배열이 됩니다. 항상 `{ "package": "...", "options": { ... } }` 객체 배열을 쓰세요.
3. **이중 등록 금지**: `.opencode/plugins/` 안에 두면서 동시에 `opencode.jsonc`의 `plugins`에도 적으면 옵션 없는 자동 발견과 옵션 있는 설정 로드가 겹칩니다. 옵션을 받는 로컬 플러그인은 `.opencode/plugins/` 바깥(`./plugins/...`)에 두세요.
4. **`opencode plugin list`의 범위**: `opencode plugin list`는 전역 설정 및 내장(`--builtin`) 중심으로 조회하며 프로젝트 로컬 `plugins` 항목은 표시하지 않습니다. 로드 여부는 `opencode --standalone debug config`와 플러그인 기동 로그(`logs/*.jsonl`)로 검증하세요.

---

## 핵심 플러그인 실전 패턴 총정리 (`V2-07` ~ `V2-34`)

### 1. `.env` 접근 및 셸 우회 차단 (`V2-07`)

[V2-07](../../../examples/opencode-v2/07-plugin-define-guard/)은 `read`/`write`/`edit`의 `event.input.path`와 `shell`의 `event.input.command`(`cat .env`, `Get-Content .env` 등)를 동시에 검사해 `.env`·`.env.*` 접근을 `--auto`에서도 원천 차단하고 `.env.example`만 허용합니다. Windows 경로(`C:\...\.env`)까지 일관되게 처리하려면 `path.win32.basename()`을 사용합니다.

### 2. 감사 로그, 셸 환경 주입, 내장 KV 스토리지 (`V2-08`)

[V2-08](../../../examples/opencode-v2/08-plugin-audit-shell/)은 세 가지 기본기를 한 파일에 묶습니다.
- **`ctx.storage`**: 별도 SQLite·JSON 파일 없이 `await ctx.storage.get("bootCount")` / `set(...)`로 상태 영속화.
- **`ctx.shell.hook("create.before")`**: 에이전트가 실행하는 셸 프로세스에만 `SEMINAR_TRACE_ID` 같은 추적·프록시 변수를 주입.
- **`ctx.tool.hook("execute.after")`**: `ev.tool`, `ev.codemode`, `ev.status`, `ev.agent`를 `logs/audit.jsonl`에 기록(파일 본문·출력 원문 대신 길이만 남겨 감사 로그 자체가 시크릿 저장소가 되는 것을 방지).

### 3. AST 분해 기반 동적 권한 평가와 이벤트 구독 (`V2-09`)

v1의 `permission.ask`는 한 번도 불리지 않았지만, v2의 **`ctx.permission.hook("evaluate")`**는 모든 권한 평가 시점에 정식으로 발화합니다([V2-09](../../../examples/opencode-v2/09-plugin-policy-events/)).

```ts
await ctx.permission.hook("evaluate", (event) => {
  // ★ v2는 "echo prep && git push --force origin main" 같은 복합 셸 명령을
  //   AST로 분해해 event.resources = ["echo prep", "git push --force origin main"]으로 전달!
  const cmds = (event.resources ?? []).map(String);
  if (event.action === "shell" && cmds.some((c) => /git\s+push\b.*--force/i.test(c))) {
    event.effect = "deny";
  }
});

await ctx.event.subscribe((ev: any) => {
  // 세션·메시지·권한 이벤트를 단일 스트림으로 수신
});
```

정적 `opencode.jsonc`가 `allow`로 열어 둔 명령이라도 런타임 조건(브랜치, 배포 금지 시간대, 사내 승인 API)에 따라 `event.effect = "deny"`로 동적 격상할 수 있습니다.

### 4. `ctx.tool.transform`으로 커스텀 도구 등록 (`V2-11`) & 내장 도구 보강 (`V2-14`)

`ctx.tool.transform((reg) => ...)`의 레지스트리는 **`list`, `get`, `namespace`, `add`, `update`, `remove`** 6개 메서드를 제공합니다.

- **커스텀 도구 등록 (`V2-11`)**: `reg.add({ id, name, options: { codemode: false }, description, input, output, async execute(args) { ... } })`.
  - **`codemode: false`**: 모델 최상위 도구 목록에 직접 노출하려면 반드시 명시(`true`면 Code Mode `execute` 내부 배치 대상).
  - **`output` JSON Schema 필수 주의**: `execute()`가 `{ output: {...}, content: [...] }`처럼 `output` 필드를 반환한다면 도구 정의에 `output` JSON Schema를 함께 선언해야 합니다. 스키마 없이 `output`을 반환하면 `Tool result declared output without an output schema` 런타임 오류가 발생합니다.

```ts
// V2-11: 커스텀 도구 등록 핵심 패턴 (.opencode/plugins/custom-tool.ts)
await ctx.tool.transform((reg: any) => {
  reg.add({
    id: "team_oncall",
    name: "team_oncall",
    options: { codemode: false },
    description: "사내 서비스의 현재 온콜 담당자와 장애 채널을 조회한다.",
    input: { type: "object", properties: { service: { type: "string" } }, required: ["service"] },
    output: { type: "object", properties: { found: { type: "boolean" }, engineer: { type: "string" } }, required: ["found"] },
    async execute(args: { service: string }) {
      const hit = ONCALL[args.service.toLowerCase()];
      return hit
        ? { output: { found: true, engineer: hit.engineer }, content: [{ type: "text", text: `${hit.team} · ${hit.engineer}` }] }
        : { output: { found: false }, content: [{ type: "text", text: `알 수 없는 서비스: ${args.service}` }] };
    },
  });
});
```

- **내장 도구 설명 보강·제거 (`V2-14`)**: `reg.update("read", (tool) => { tool.description += " [TEAM-HINT: ...]"; })`는 반환값이 아니라 **`tool` 객체를 제자리(in-place)에서 수정**합니다. `reg.remove("websearch")`로 불필요한 내장 도구를 제거하거나 `reg.namespace(...)`로 네임스페이스 단위 조작도 가능합니다. 같은 플러그인에서 `ctx.app.version`, `ctx.agent.list()`, `ctx.skill.list()`로 런타임 상태를 인트로스펙션할 수 있습니다.

```ts
// V2-14: 내장 도구 설명 제자리 수정 + 도구 제거 + 런타임 인트로스펙션
await ctx.tool.transform((reg: any) => {
  reg.update("read", (tool: any) => {
    tool.description = `${tool.description} [TEAM-HINT: *.example을 우선 확인하세요.]`;
  });
  reg.remove("websearch");
});
const { data: agents } = await ctx.agent.list(); // ctx.app.version (예: "2.6.7") 함께 조회 가능
```

### 5. `execute.after` 도구 출력 시크릿 마스킹 (`V2-12`)

`.env` 파일 읽기를 막아도 애플리케이션 로그(`sample-app.log`)나 MCP 진단 트레이스 안에 `sk-live-...`, `Bearer <JWT>`, `postgres://user:pass@`가 섞여 있을 수 있습니다. [V2-12](../../../examples/opencode-v2/12-plugin-output-redaction/)와 [V2-33](../../../examples/opencode-v2/33-combined-incident-response/)는 `execute.after`에서 **`ev.result.content[].text`** 배열과 `ev.result.output`을 모두 치환해 원문 비밀값이 LLM 요청 본문에 단 한 글자도 들어가지 않도록 차단합니다.

```ts
// V2-12: 모델이 받는 실제 도구 결과(ev.result.content[].text) 마스킹
const redact = (s: string) =>
  s.replace(/sk-live-[A-Za-z0-9]{8,}/g, "[REDACTED-API-KEY]")
   .replace(/Bearer\s+[A-Za-z0-9._-]{12,}/g, "Bearer [REDACTED-TOKEN]");

await ctx.tool.hook("execute.after", (ev: any) => {
  if (Array.isArray(ev.result?.content)) {
    for (const part of ev.result.content) {
      if (typeof part?.text === "string") part.text = redact(part.text);
    }
  }
  if (typeof ev.result?.output?.output === "string") {
    ev.result.output.output = redact(ev.result.output.output);
  }
});
```

### 6. 네이티브 `ctx.vcs` 브랜치 가드 (`V2-27`)

v1에서는 `child_process`로 `git symbolic-ref`를 직접 띄워야 했지만, v2에서는 **`ctx.vcs`** 네이티브 API로 서브프로세스 없이 Git 상태를 조회합니다([V2-27](../../../examples/opencode-v2/27-plugin-vcs-branch-guard/)).

- `await ctx.vcs.get()` → `{ location, data: { provider: "git", branch: { current: "main", default: "main" } } }`
- `await ctx.vcs.branch.list()` → `{ location, data: ["feature/...", "main"] }`
- `await ctx.vcs.status()` → `{ location, data: [{ file, additions, deletions, status }] }`
- `await ctx.vcs.diff({ mode: "working" | "branch" })` → **`mode` 인자 필수!** 누락 시 `SchemaError(Missing key at ["mode"])`

**`ctx.vcs` 3대 실측 주의사항**:
1. `setup()` 초반에는 VCS 워처가 아직 초기화 중이라 `ctx.vcs.get()`이 빈 `{ branch: {} }`를 반환할 수 있습니다. **절대 `setup()`에서 브랜치를 캐시하지 말고 `execute.before` 시점에 실시간 호출**하세요.
2. `ctx.vcs.base()`는 업스트림이 없는 로컬 피처 브랜치나 `--worktree`의 **detached HEAD**에서 `Vcs.DiffError: Choose a review base` 예외를 던집니다([V2-27](../../../examples/opencode-v2/27-plugin-vcs-branch-guard/), [V2-34](../../../examples/opencode-v2/34-combined-pr-gate-worktree/)). 보호 가드에는 `get()`/`branch.list()`/`status()`/`diff({ mode: "working" })`을 쓰고 보조 호출은 `try/catch`로 감싸세요.
3. git 저장소가 아니거나 detached HEAD에서는 fail-open으로 에이전트를 막지 않는 편이 안전하며, 보호 브랜치가 아닌 `feature/*`에서도 `git push origin HEAD:main`처럼 목적지가 보호 브랜치인 푸시는 별도로 차단하세요.

### 7. 저장 직후 자동 검증과 `ctx.storage.scan({ prefix })` (`V2-28`)

[V2-28](../../../examples/opencode-v2/28-plugin-format-on-save-and-storage/)은 `write`/`edit` 직후 `execute.after`에서 `.py`/`.json` 정적 검사를 돌려 `[auto-check]` 블록을 `ev.result.content[].text` 뒤에 덧붙여 모델이 다음 턴에 즉시 고치게 하고, 파일별 누적 검사 이력을 `ctx.storage`에 저장해 별도 프로세스 재기동 뒤에도 유지합니다.

> **실측 함정 — `ctx.storage.scan`의 필수 `prefix`**:
> - `ctx.storage.scan()` (인자 생략) → `TypeError: undefined is not an object (evaluating 'D.prefix')`
> - `ctx.storage.scan({})` (`prefix` 미지정) → **빈 배열 `{ entries: [] }` 반환!**
> - **올바른 호출**: 키를 `file:<경로>`처럼 네임스페이스 접두사로 저장하고 반드시 **`await ctx.storage.scan({ prefix: "file:" })`**로 조회하세요.

```ts
// V2-28: execute.after 저장 직후 검사 + ctx.storage 영속 이력 갱신 핵심
const key = `file:${relPath}`;
const prev = (await ctx.storage.get(key)) as FileCheckRecord | undefined;
const next = {
  file: relPath,
  totalChecks: (prev?.totalChecks ?? 0) + 1,
  issueChecks: (prev?.issueChecks ?? 0) + (issues.length > 0 ? 1 : 0),
  cleanChecks: (prev?.cleanChecks ?? 0) + (issues.length === 0 ? 1 : 0),
};
await ctx.storage.set(key, next);
const tracked = await ctx.storage.scan({ prefix: "file:" }); // { entries: [{ key, value }] }
```

### 8. 세션 동적 지시(`instructions.entry`), 압축 훅과 `aisdk` 훅 (`V2-29`)

v1의 불안정한 `experimental.chat.system.transform`과 `experimental.session.compacting`이 v2에서 정식 **`ctx.session.instructions.entry`**와 **`ctx.session.hook`**으로 승격되었습니다([V2-29](../../../examples/opencode-v2/29-plugin-session-instructions-and-compaction/)).

- **5가지 `ctx.session.hook` 이벤트**:
  - `"prompt"`: 첫 모델 요청 직전 (`instructions.entry.put/remove`의 최적 지점)
  - `"context"`: 매 메인 에이전트 턴 LLM 요청 조립 시점 (`{ sessionID, model, system, messages, options, agent, tools }`)
  - `"compaction"`: `/compact` 또는 `ctx.session.compact({ sessionID })` 실행 시점 — 압축해도 절대 잊으면 안 되는 불변 사실 주입
  - `"title"` / `"generate"`: 세션 제목 자동 생성 및 `ctx.session.generate` 시점
- **4대 실측 주의사항 (`V2-29`)**:
  1. `ctx.session.instructions.entry.put({ sessionID, key, value })`: 내용 키는 반드시 **`value`**(`content`/`text`가 아님 — 누락 시 `SchemaError`). 시스템 프롬프트에 `<context key="...">...</context>`로 자동 렌더링됩니다.
  2. **프롬프트 캐시 스냅샷 동결(Freeze) vs 실시간 주입**: 기존 세션(`--session`)에서 `instructions.entry.put/remove`를 호출하면 `list()` 저장소는 즉시 바뀌지만, **이미 시작된 세션의 `<context>` 시스템 접두사는 프롬프트 캐시 안정성을 위해 첫 스냅샷을 유지**합니다(새 세션부터 반영). 매 턴 실시간으로 바뀌어야 하는 상태(예: 장애 경보 해제 `alertActive=false`)는 `ctx.session.hook("context")`의 `ev.system.push({ type: "text", text })`로 주입하세요!
  3. **`ev.system`은 문자열 배열이 아니라 `{ type: "text", text: string }` 객체 배열**입니다(v1의 `output.system.push("문자열")`과 다름).
  4. **`ctx.aisdk.hook("sdk" | "language")`**: 표준 프로바이더(`openai-compatible` 등)는 내장 어댑터가 처리하므로, `aisdk.hook`은 `gitlab-ai-provider`, `sap-ai-core` 같은 외부 `aisdk:` 어댑터 커스터마이징 용도로 사용합니다.

```ts
// V2-29: 정적/세션 접두사 지시(prompt) vs 실시간 턴 상태(context) vs 압축 불변 사실(compaction)
await ctx.session.hook("prompt", async (ev: any) => {
  await ctx.session.instructions.entry.put({
    sessionID: ev.sessionID,
    key: "workspace-brief",
    value: workspaceMarkdown, // ★ 키 이름은 반드시 value! → <context key="workspace-brief"> 렌더링
  });
});

await ctx.session.hook("context", (ev: any) => {
  ev.system.push({ type: "text", text: `[CONTEXT] turn=${turn} alertActive=${alertActive}` });
});

await ctx.session.hook("compaction", (ev: any) => {
  ev.system.push({ type: "text", text: compactionFactsMarkdown });
});
```

### 9. 200+ 케이스 규칙 표 위험 명령 가드 (`V2-30`) & v1→v2 포팅 (`V2-31`)

- **[V2-30](../../../examples/opencode-v2/30-plugin-dangerous-commands-and-options/)**: `rm -rf /`, `git push --force`(`--force-with-lease`는 허용), `DROP TABLE`, `curl | sh`, `chmod 777 /` 등 9개 규칙을 순수 모듈 `rules.mjs`로 분리하고 **`node --test`로 200+ 케이스(차단 174 + 허용 89 + 옵션·한도 6)**를 1초 안에 검증합니다. `echo x & rm -rf /`, `git -C repo reset --hard`, `bash <(curl …)`처럼 표기만 바꾼 명령도 막지만, 변수에 담아 실행하는 명령이나 스크립트 파일 안의 명령은 막지 못합니다. 팀 도입 시 `options.mode: "audit"`로 1주일간 오탐을 관찰한 뒤 `"enforce"`로 전환하는 패턴이 효과적입니다.
- **[V2-31](../../../examples/opencode-v2/31-plugin-v1-to-v2-porting/)**: v1 5-in-1 플러그인을 v2로 포팅하며 레거시 v1 파일의 조용한 fail-open(`PluginModule.LoadError`)과 `shell.hook("env")` 무음 미발화 vs `shell.hook("create.before")` 실동작을 증명합니다.

### 10. 종합 캡스톤 패턴 (`V2-10` · `V2-32` · `V2-33` · `V2-34`)

실제 프로덕션에서는 플러그인 단독이 아니라 **다중 방어(Defense in Depth)**로 엮습니다.
- **[V2-10](../../../examples/opencode-v2/10-combined-team-platform/) & [V2-33](../../../examples/opencode-v2/33-combined-incident-response/) (장애 대응 플랫폼)**: `incident-responder` 에이전트(`shell: deny`) + `incident-runbook` 스킬(템플릿) + `alerts`/`status` 2종 Code Mode MCP(단일 `execute` 4회 호출 조인 + SQLite `mode=ro`) + `incident-security.ts` 플러그인(`.env` 차단 + `path.relative()` 기반 `reports/` 경로 탈출 차단 + Code Mode 내부 호출 포함 재귀 시크릿 마스킹 + JSONL 감사).
- **[V2-34](../../../examples/opencode-v2/34-combined-pr-gate-worktree/) (CI/PR 게이트 파이프라인)**: `--worktree` 격리 + `pr-reviewer` 읽기 전용 에이전트 + `pr-gate.ts`(보호 브랜치 차단 + `TODO(NO-MERGE)`/`DEBUG_SECRET` 품질 마커 차단 + `pr_diff_gate` 커스텀 도구에서 `ctx.vcs.status()`·`diff({ mode: "working" })`·`ctx.worktree.list({ projectID })` 호출, 여기서 **`projectID` 필수!**) + `opencode stats --json --project . --all --full` 텔레메트리 수집. 플러그인 로그 파일이 `git status`를 오염시키지 않도록 `.gitignore`에 `logs/`를 등록하고 플러그인에서도 필터링합니다.

```ts
// V2-33 / V2-34 실전 방어 패턴: path.relative() 경로 탈출 차단 + worktree 호환 상태 조회
const resolved = path.resolve(ctx.location.directory, targetPath);
const rel = path.relative(reportsDir, resolved);
if (rel.startsWith("..") || path.isAbsolute(rel)) {
  throw new Error("[scope-guard] reports/ 폴더 바깥 쓰기는 차단됩니다.");
}
const worktrees = await ctx.worktree.list({ projectID: ctx.location.project.id }); // projectID 필수!
const workingDiff = await ctx.vcs.diff({ mode: "working" });                       // mode 필수!
```

---

## 고급 확장: CLI 플러그인, `ctx.rpc`, 패키지 자동 업데이트

### 1. CLI 플러그인 (`~/.config/opencode/cli.json`)

서버 측 `opencode.jsonc` 플러그인은 모든 클라이언트(TUI·웹·API·`run`)에 공통으로 실행됩니다. 반면 터미널 TUI의 화면 렌더링, 키바인딩, 로컬 인터랙션만 확장하고 싶을 때는 **`~/.config/opencode/cli.json`**에 CLI 전용 플러그인을 등록해 서버 플러그인과 책임을 분리합니다.

### 2. 플러그인 간·클라이언트 RPC (`ctx.rpc`)

`ctx.rpc`를 사용하면 플러그인이 구조화된 RPC 메서드를 서버에 노출해 다른 플러그인, CLI 플러그인, 혹은 `@opencode/client` 기반 커스텀 UI에서 직접 호출할 수 있습니다. 파일 기반 IPC나 임시 HTTP 서버를 따로 띄우지 않고도 공유 백그라운드 서비스 안에서 안전하게 통신할 수 있습니다.

### 3. 패키지 플러그인 배포·자동 업데이트·자동 롤백

팀 공용 플러그인을 사내 npm 레지스트리나 Git 저장소로 배포할 때는 `opencode plugin` CLI와 버전 범위 선언을 사용합니다.

```jsonc
// opencode.jsonc
{
  "plugins": [
    "@acme/opencode-security-plugin@^1.2.0",
    { "package": "./plugins/local-guard", "options": { "mode": "enforce" } }
  ]
}
```

```bash
opencode plugin add @acme/opencode-plugin    # 전역 설정에 패키지 플러그인 설치·추가
opencode plugin list --builtin               # 전역 및 내장 서버 플러그인 조회
opencode plugin check                        # 패키지 플러그인 업데이트 가능 여부 확인
opencode plugin update                       # 패키지 플러그인 일괄 업데이트
opencode plugin remove @acme/opencode-plugin # 전역 설정에서 제거
```

Semver 범위(`^1.2.0`, `@latest`)나 Git 브랜치로 선언한 패키지 플러그인은 **서버 시작 시 및 24시간 주기**로 업데이트를 확인하며, 새 버전 로드 중 예외가 발생하면 **직전 정상 버전으로 자동 롤백**되어 팀 전체의 개발 환경이 한꺼번에 멈추는 사고를 막아 줍니다.

다음 장에서는 지금까지 다룬 모든 실측 함정과 증상을 한눈에 찾아 바로 고칠 수 있는 종합 문제 해결 가이드를 제공합니다. → [5. 문제 해결 및 진단 가이드](05-troubleshooting.md)
