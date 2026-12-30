# 5. OpenCode v2 문제 해결 및 체계적 진단 가이드

이 문서는 OpenCode v2(`2.6.7`)와 34개 예제(`V2-01`~`V2-34`)를 직접 검증하며 마주친 모든 증상·실측 함정·오류 메시지를 원인별로 정리한 트러블슈팅 사전입니다.
모든 진단 명령과 해결책은 **opencode v2.6.7**에서 직접 확인했습니다.

---

## 체계적 진단 플로우차트: 어디서 막혔는지 30초 안에 가르기

OpenCode v2는 클라이언트-서버 분리 구조이므로, 문제가 생기면 먼저 **클라이언트(CLI/TUI) ↔ 공유 백그라운드 서비스 ↔ 프로젝트 설정·확장** 중 어느 층인지 갈라내야 시간을 아낍니다.

```text
  [문제 발생]
       │
       ├── 1) CLI 플래그 오류 / 경로 문제 / 서버 접속 401인가?
       │       └─→ [클라이언트·서버 연결 층]
       │            · opencode --version (v2.6.7 확인)
       │            · opencode debug paths (--standalone 없이!)
       │            · opencode service status (또는 --standalone 격리 재현)
       │            · --server 접속 시 OPENCODE_PASSWORD 및 /api/* 경로 확인
       │
       ├── 2) 개인 설정·이전 세션과 섞이거나, 재시작해도 옛 설정이 남는가?
       │       └─→ [공유 백그라운드 서비스 층]
       │            · opencode reload (또는 opencode service restart)
       │            · 격리 재현: opencode --standalone --print-logs --log-level debug ...
       │            · CI/테스트: 반드시 --standalone + 임시 XDG_* 환경 변수 사용
       │
       └── 3) 설정·권한·스킬·MCP·플러그인이 의도대로 안 움직이는가?
               └─→ [프로젝트 설정·확장 층]
                    · 설정/우선순위 → opencode --standalone debug config
                    · 에이전트/권한 → opencode --standalone debug agents
                    · MCP 서버 상태 → 워밍업 후 opencode mcp list / 직접 initialize 파이프
                    · 플러그인 로드 → --print-logs --log-level warn + 기동 마커 JSONL 확인
```

### 모델 없이 10초 만에 확인하는 핵심 진단 명령

```bash
opencode --version                                        # 버전 확인 (opencode v2.6.7)
opencode debug paths                                      # 전역 경로 확인 (--standalone 금지!)
opencode debug paths config                               # 특정 경로만 단건 조회
opencode service status                                   # 공유 백그라운드 서비스 상태
opencode --standalone debug config                        # 5계층 설정 소스 배열과 치환·정규화 결과
opencode --standalone debug agents                        # 에이전트별 최종 permissions 규칙
opencode mcp list                                         # 워밍업된 서비스의 MCP 서버 상태(✓/✗/○)
opencode reload                                           # 실행 중인 서버 설정·스킬·에이전트 리로드
opencode stats --json --project . --all --full            # 프로젝트 단위 토큰·도구 실패율 집계
opencode --standalone --print-logs --log-level debug run --auto "안녕"
```

> **주의**: `--print-logs`로 서버 측 로그(플러그인 로드 경고, 설정 파싱 경고 등)를 터미널 stderr에 보려면 **`--standalone`과 함께** 실행해야 하며, `--log-level` 값은 반드시 **소문자**(`all`, `trace`, `debug`, `info`, `warn`, `warning`, `error`, `fatal`, `none`)여야 합니다.

---

## 1. 서비스 · 서버 · CLI 문제 ([1장](01-service-and-config.md))

| 증상 / 오류 메시지 | 원인 (`v2.6.7` 실측) | 확인과 해결 |
|---|---|---|
| `opencode debug paths --standalone` 실행 시 플래그 오류 | `debug paths`는 서버에 붙지 않는 로컬 명령이라 `--standalone` 플래그가 없음 ([V2-15](../../../examples/opencode-v2/15-config-variables-and-precedence/)) | `--standalone`을 빼고 `opencode debug paths`로 실행 |
| `--log-level DEBUG` 또는 `ERROR` 오류 | v2 CLI는 소문자 레벨만 허용 | `--log-level debug` / `--log-level warn`처럼 소문자 지정 |
| `opencode serve`의 `/api/info`, `/openapi.json` 호출 시 `401 UnauthorizedError` | 비밀번호 미지정 시 랜덤 비밀번호가 자동 생성되어 Basic Auth 강제 ([V2-16](../../../examples/opencode-v2/16-serve-and-http-api/)) | `curl -u opencode:<password>` 또는 `OPENCODE_PASSWORD=<pw>` 설정 (`OPENCODE_SERVER_PASSWORD`로 고정 가능) |
| `curl http://127.0.0.1:4096/session`이 JSON 대신 `<!doctype html>` 200 반환 | `/api/` 접두사가 없는 경로는 웹 UI(SPA) 폴백으로 처리됨 ([V2-16](../../../examples/opencode-v2/16-serve-and-http-api/)) | 반드시 `/api/session`, `/api/info`, `/api/command`, `/api/skill` 등 `/api/*` 경로 사용 |
| `opencode run --server <url>`이 `--standalone`과 충돌 | `--server`와 `--standalone`은 상호 배타적. 테스트 하네스 기본값에 주의 ([V2-16](../../../examples/opencode-v2/16-serve-and-http-api/)) | 외부 서버 접속 시 `--standalone` 제거 (`sb.opencode(..., standalone=False)`) |
| 자동화 테스트가 내 개인 설정·세션 DB를 건드림 | 기본 모드가 공유 백그라운드 서비스에 접속함 | 테스트·CI에서는 항상 `--standalone` + 격리된 `XDG_CONFIG_HOME`/`XDG_DATA_HOME`/`XDG_CACHE_HOME`/`XDG_STATE_HOME` 사용 |
| `--archived`로 실행했는데 `opencode session list --format json`에 보임 | `v2.6.7`에서 `--archived`는 `info.time.archived`를 찍어 TUI와 `--continue`에서는 제외하지만, `session list` JSON과 `stats --json`에는 표시됨 ([V2-17](../../../examples/opencode-v2/17-session-lifecycle-and-fork/)) | 정상 동작. `--continue`는 아카이브 세션을 확실히 건너뜀. 필터링이 필요하면 `info.time.archived` 필드 확인 |
| `opencode debug skill` 또는 `opencode run --command`가 없다는 오류 | 두 기능 모두 v2.6.7 CLI에서 제거됨 ([V2-04](../../../examples/opencode-v2/04-skills-hotreload/), [V2-21](../../../examples/opencode-v2/21-skill-description-and-permissions/), [V2-24](../../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/)) | 스킬 조회는 `ctx.skill.list()` / `GET /api/skill`, 명령 실행은 TUI `/명령` · `POST /api/session/{id}/command` · `ctx.session.command()` 사용 |
| `opencode session delete <원본ID>` 후에도 `--fork` 세션이 남아 있음 | `--fork`는 자식 세션이 아니라 독립된 형제 최상위 세션(`(fork #1)`)으로 생성됨 ([V2-17](../../../examples/opencode-v2/17-session-lifecycle-and-fork/)) | 정상 동작. 분기 세션도 지우려면 해당 분기 ID를 별도로 삭제 |

---

## 2. 설정 계층 · 변수 치환 · 권한 정책 문제 ([1장](01-service-and-config.md))

| 증상 / 오류 메시지 | 원인 (`v2.6.7` 실측) | 확인과 해결 |
|---|---|---|
| `OPENCODE_CONFIG`로 넘긴 정책이 프로젝트 설정에 밀려 적용 안 됨 | 5계층 순서에서 `OPENCODE_CONFIG`(2위)는 프로젝트 설정(3·4위)보다 **먼저** 로드됨 ([V2-15](../../../examples/opencode-v2/15-config-variables-and-precedence/)) | 프로젝트보다 강하게 덮어쓰려면 5위 최상위 계층인 `OPENCODE_CONFIG_CONTENT='{"..."}'` 사용 |
| 모노레포 하위 패키지 `packages/a/opencode.jsonc` 설정이 루트 `.opencode/opencode.jsonc`에 덮어써짐 | 모든 직접 `opencode.jsonc`(3위)가 로드된 뒤 모든 `.opencode/opencode.jsonc`(4위)가 로드됨 ([V2-15](../../../examples/opencode-v2/15-config-variables-and-precedence/)) | `opencode --standalone debug config`로 배열 순서를 확인하고, 저장소 내 설정 파일 위치를 직접 파일 또는 `.opencode/` 한쪽으로 통일 |
| `{env:VAR}` 또는 `{file:./key.txt}` 값이 빈 문자열 `""`로 들어감 | v2.6.7은 미설정 환경 변수나 누락 파일을 크래시시키지 않고 `""`로 치환. `{file:}` 상대 경로는 설정 파일 폴더 기준 ([V2-15](../../../examples/opencode-v2/15-config-variables-and-precedence/)) | 같은 셸에 환경 변수가 export되었는지, 상대 경로가 `opencode.jsonc` 위치 기준인지 확인 (`${VAR}` 문법은 불가) |
| `debug config`에서 `apiKey`가 `"***"`라 실제 주입됐는지 모르겠음 | `provider.<id>.options.apiKey`는 출력 시 항상 `"***"`로 마스킹됨 ([V2-15](../../../examples/opencode-v2/15-config-variables-and-precedence/)) | 실제 LLM 요청 헤더나 짧은 테스트 요청으로 확인. 일반 문자열 필드는 마스킹되지 않으므로 공유 전 주의 |
| `permissions`에 `deny`를 적었는데 명령·스킬이 그대로 허용됨 | **last-match-wins** 평가. 구체적 `deny` 뒤에 `{ "resource": "*", "effect": "allow" }`가 온 경우 ([V2-02](../../../examples/opencode-v2/02-config-layers-policy/), [V2-21](../../../examples/opencode-v2/21-skill-description-and-permissions/)) | 넓은 `*` 규칙을 항상 배열 앞쪽에, 구체적 예외를 뒤쪽에 배치하고 `debug agents`로 확인 |
| `opencode run`에서 `ask` 도구가 즉시 `permission.rejected`로 거절됨 | 비대화형 실행에는 승인할 사용자가 없어 `ask`가 자동 거절됨 | 자동화가 의도된 실행이면 `--auto` 추가(단 `deny`는 `--auto`로도 절대 안 열림) |
| 에이전트가 프로젝트 바깥 파일을 읽음 | v2에서는 `external_directory`가 기본 허용됨 | `permissions`에 명시적 `deny` 규칙과 플러그인 `path.relative()` 범위 가드([V2-33](../../../examples/opencode-v2/33-combined-incident-response/)) 추가 |
| `subagent` 자식 세션에서 특정 도구가 아예 안 보이고 `No tool named` 오류 | `mode: subagent` 에이전트에서 `resource: "*"`로 `deny`한 도구는 스키마 자체에서 제거됨 ([V2-18](../../../examples/opencode-v2/18-subagent-delegation-and-isolation/)) | 의도된 이중 격리 동작. 필요 시 해당 에이전트 마크다운의 `permissions` 수정 |

---

## 3. 스킬 문제 ([2장](02-skills.md))

| 증상 / 오류 메시지 | 원인 (`v2.6.7` 실측) | 확인과 해결 |
|---|---|---|
| `skill({ name: "..." })` 호출 시 스키마 오류 | v2 `skill` 도구의 인자 이름이 `name` → **`id`**로 변경됨 ([V2-19](../../../examples/opencode-v2/19-skill-code-review-and-adr/), [V2-20](../../../examples/opencode-v2/20-skill-log-analysis-and-secret-scan/)) | 프롬프트·테스트·문서의 모든 `name`을 `id`로 수정 |
| `disable-model-invocation: true`를 넣었는데 모델이 스킬을 열어 버림 | v2.6.7에서 `<available_skills>` 목록에서만 숨기는 **소프트 숨김(`autoinvoke: false`)**일 뿐 직접 `skill({ id })` 호출은 여전히 성공 ([V2-21](../../../examples/opencode-v2/21-skill-description-and-permissions/)) | 강제 차단은 반드시 `permissions` `effect: "deny"` 또는 `policies` `action: "skill.use", effect: "deny"` 사용 |
| `ctx.skill.transform`에서 `reg.remove("my-fs-skill")`을 불렀는데 파일시스템 스킬이 안 지워짐 | 로컬 플러그인 `ctx.skill.transform`(2단계)이 `.opencode/skills/*` 파일시스템 로더(3단계)보다 **먼저** 실행됨 ([V2-22](../../../examples/opencode-v2/22-skill-dynamic-transform/)) | 파일시스템 폐기 스킬 제거는 `opencode.jsonc`의 `policies: [{ "action": "skill.use", "resource": "<id>", "effect": "deny" }]` 사용 |
| 플러그인 `setup()`에서 `await ctx.skill.list()`를 불렀더니 내장 스킬 2개만 보임 | `setup()` 시점에는 아직 후속 내장(`browser`)과 파일시스템 스킬이 합류 전 ([V2-22](../../../examples/opencode-v2/22-skill-dynamic-transform/)) | 전체 최종 인벤토리 조회는 도구 훅(`execute.before`)이나 세션 시작 이후 시점에 호출 |
| 스킬이 자동 선택되지 않거나 동봉된 `references/` 파일을 안 읽음 | `description`에 실제 사용자 발화 키워드가 없거나, `<skill_files>`가 샘플링되어 본문에 파일 경로 안내가 빠짐 ([V2-19](../../../examples/opencode-v2/19-skill-code-review-and-adr/), [V2-21](../../../examples/opencode-v2/21-skill-description-and-permissions/)) | `description`에 3요소(무엇+언제+트리거 문구) 작성, `SKILL.md` 본문에 동봉 파일 상대 경로와 읽는 시점 명시 |
| `shell`이 `deny`된 에이전트에서 스크립트 스킬이 실패 | 스크립트 번들 스킬은 `shell` 도구 실행 권한이 필수 ([V2-32](../../../examples/opencode-v2/32-combined-three-ways/)) | `shell` 금지 에이전트에서는 스크립트 스킬 대신 MCP 서버 또는 플러그인 커스텀 도구 사용 |

---

## 4. MCP & Code Mode 문제 ([3장](03-mcp.md))

| 증상 / 오류 메시지 | 원인 (`v2.6.7` 실측) | 확인과 해결 |
|---|---|---|
| `"enabled": false`를 넣었는데 MCP 서버가 계속 연결되어 실행됨 | v2 네이티브 `mcp.servers` 스키마에서 `"enabled": false`는 **오류 없이 무시**됨 ([V2-24](../../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/)) | 반드시 **`"disabled": true`**로 변경 |
| 모델의 도구 목록에 MCP 서버 도구가 안 보임 | v2 기본값이 **Code Mode (`execute`)**라 개별 도구 스키마를 최상위에 나열하지 않음 ([V2-05](../../../examples/opencode-v2/05-mcp-local-codemode/)) | 정상 동작 (`execute` 안에서 `await tools.<서버>.<도구>(args)` 호출). 최상위 직접 노출이 꼭 필요하면 서버에 `"codemode": false` |
| `opencode --standalone mcp list`가 `No MCP servers configured` 출력 | v2.6.7은 프로젝트 MCP 서버를 첫 세션 턴까지 **지연 연결(lazy-connect)**함 ([V2-25](../../../examples/opencode-v2/25-mcp-pitfalls-and-recovery/)) | 공유 서비스/`opencode serve`에서 세션 1회 실행(워밍업) 후 `opencode mcp list` 확인, 또는 도구 훅에서 `ctx.mcp.list()` 조회 |
| 로컬 MCP 서버가 `failed: Request timed out` | `stdout`에 줄바꿈 없는 배너/디버그 출력이 섞여 JSON-RPC 프레이밍이 깨짐 ([V2-25](../../../examples/opencode-v2/25-mcp-pitfalls-and-recovery/)) | `printf '{"jsonrpc":"2.0","id":1,"method":"initialize",...}\n' \| python3 server.py`로 첫 줄이 순수 JSON인지 확인, 모든 로그는 `sys.stderr`로 분리 |
| `failed: Connection closed: MCP server process exited with code 2` | 필수 `{env:VAR}` 누락 또는 서버 기동 중 예외 ([V2-25](../../../examples/opencode-v2/25-mcp-pitfalls-and-recovery/)) | 환경 변수 설정 후 재실행, 서버 코드에서 도구 실행부를 `try/except`로 감싸 `isError: true` 반환 |
| 원격 HTTP MCP가 401인데 메시지가 비어 있거나 OAuth 로그인을 요구함 | `"oauth"` 키 미지정 시 OAuth 자동 탐색이 동작 ([V2-06](../../../examples/opencode-v2/06-mcp-remote-reconnect/)) | 고정 Bearer 토큰 서버에는 **`"oauth": false`** 명시, 서버의 `GET`도 인증을 먼저 검사해 `401`(인증 후 `405`), `DELETE → 204` 응답 |
| `ctx.mcp.transform`에서 동적 등록한 서버가 첫 실행에 안 보이거나 `SchemaError` | ① `reg.add` 대신 **`reg.set`** 미사용 ② **`await ctx.mcp.reload()`** 누락 ③ `env` 대신 **`environment`** 미사용 ④ `timeout`에 숫자 전달 ([V2-26](../../../examples/opencode-v2/26-mcp-dynamic-plugin-transform/)) | `reg.set(name, { ..., environment: {...}, timeout: { startup, catalog, execution } })` 작성 후 반드시 `await ctx.mcp.reload()` 호출 |
| 직접 짠 stdio MCP 서버가 연결 직후 모르는 메서드 오류 | v2.6.7이 기본 `protocol: "auto"`에서 `server/discover` 프로브를 먼저 전송 ([V2-24](../../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/)) | 알 수 없는 메서드에 JSON-RPC `-32601` 오류를 정상 응답하거나, 서버 설정에 `"protocol": "legacy"` 지정 |

---

## 5. 플러그인 · VCS · 스토리지 · 세션 훅 문제 ([4장](04-plugins.md))

| 증상 / 오류 메시지 | 원인 (`v2.6.7` 실측) | 확인과 해결 |
|---|---|---|
| v1 `.opencode/plugins/*.js`를 넣었는데 오류 없이 실행되고 보안 가드가 뚫림 (fail-open) | v1 함수 export는 `WARN PluginModule.LoadError ... SchemaError(Missing key at ["default"])`로 건너뛰고 세션은 계속 진행 ([V2-31](../../../examples/opencode-v2/31-plugin-v1-to-v2-porting/)) | `export default Plugin.define({ id, async setup(ctx) { ... } })`로 포팅, `--print-logs --log-level warn`과 기동 마커 JSONL로 검증 |
| `execute.before`에서 `bash` 또는 `filePath`를 막았는데 그대로 통과됨 | v2에서 셸 도구는 **`shell`**, 파일 경로 인자는 **`path`**로 변경 ([V2-07](../../../examples/opencode-v2/07-plugin-define-guard/), [V2-31](../../../examples/opencode-v2/31-plugin-v1-to-v2-porting/)) | `ev.tool === "shell"`, `ev.input?.path ?? ev.input?.filePath` 사용 |
| `ctx.shell.hook("env", ...)`를 등록했는데 셸 환경 변수가 비어 있음 | `v2.6.7`에서 `shell.hook("env")`는 예외 없이 무시되고 발화하지 않음 ([V2-31](../../../examples/opencode-v2/31-plugin-v1-to-v2-porting/)) | 반드시 **`ctx.shell.hook("create.before", (ev) => { ev.env = { ...ev.env, ... }; })`** 사용 |
| `execute.after`에서 `output.output`을 마스킹했는데 모델이 여전히 원본 시크릿을 봄 | v2에서 모델 컨텍스트로 들어가는 본문은 **`ev.result.content[].text`** 배열 ([V2-12](../../../examples/opencode-v2/12-plugin-output-redaction/), [V2-31](../../../examples/opencode-v2/31-plugin-v1-to-v2-porting/)) | `ev.result.content[].text`와 `ev.result.output` 양쪽을 모두 치환 |
| `opencode.jsonc` `plugins[].options` 플러그인이 로드되지 않음 | `package`에 단일 `.ts` 파일 경로(`configured plugin path must be a directory`) 또는 튜플/맵 문법(`skipped malformed recognized value`) 사용 ([V2-30](../../../examples/opencode-v2/30-plugin-dangerous-commands-and-options/)) | `package.json`이 있는 디렉터리 경로 + `{ "package": "./plugins/dir", "options": {...} }` 형식 사용 (`.opencode/plugins/`와 중복 금지) |
| `ctx.storage.scan()`에서 `TypeError` 또는 `scan({})`이 빈 배열 반환 | `scan()`은 인자 필수(`D.prefix`), `scan({})`은 v2.6.7에서 빈 `{ entries: [] }` 반환 ([V2-28](../../../examples/opencode-v2/28-plugin-format-on-save-and-storage/)) | 키에 `file:` 같은 접두사를 붙이고 반드시 **`ctx.storage.scan({ prefix: "file:" })`**로 조회 |
| `ctx.vcs.get()`이 `setup()`에서 빈 `{ branch: {} }` 반환 | `setup()` 시점에 VCS 워처가 아직 초기화 중일 수 있음 ([V2-27](../../../examples/opencode-v2/27-plugin-vcs-branch-guard/)) | `setup()`에서 캐시하지 말고 `execute.before` 훅 시점에 실시간 호출 |
| `ctx.vcs.base()`가 `Vcs.DiffError: Choose a review base` 예외 발생 | 업스트림 없는 로컬 피처 브랜치 또는 `--worktree`의 **detached HEAD** 상태 ([V2-27](../../../examples/opencode-v2/27-plugin-vcs-branch-guard/), [V2-34](../../../examples/opencode-v2/34-combined-pr-gate-worktree/)) | `ctx.vcs.status()`와 `ctx.vcs.diff({ mode: "working" })` 사용, `vcs.base()`는 `try/catch`로 감싸기 |
| `ctx.vcs.diff()` 또는 `ctx.worktree.list()`에서 `SchemaError` | `diff()`는 **`{ mode: "working" \| "branch" }`**, `worktree.list()`는 **`{ projectID: ctx.location.project.id }`** 인자 필수 ([V2-27](../../../examples/opencode-v2/27-plugin-vcs-branch-guard/), [V2-34](../../../examples/opencode-v2/34-combined-pr-gate-worktree/)) | 필수 키를 객체 인자로 전달 |
| 재개 세션(`--session`)에서 `instructions.entry.remove`를 했는데 `<context>`가 시스템 프롬프트에 남아 있음 | 프롬프트 캐시 안정성을 위해 이미 시작된 세션의 `<context>` 시스템 접두사는 첫 스냅샷을 유지(새 세션부터 반영) ([V2-29](../../../examples/opencode-v2/29-plugin-session-instructions-and-compaction/)) | 매 턴 즉시 바뀌어야 하는 실시간 상태는 `ctx.session.hook("context")`의 `ev.system.push({ type: "text", text })`로 주입 (`put`의 키는 반드시 `value`) |
| 커스텀 도구 실행 시 `Tool result declared output without an output schema` | `execute()` 반환 객체에 `output` 필드를 넣으면서 도구 정의에 `output` 스키마를 빠뜨림 ([V2-11](../../../examples/opencode-v2/11-plugin-custom-tool/)) | `reg.add({ ..., output: { type: "object", ... } })` 스키마 선언 또는 반환에서 `output` 제외 |
| `ctx.vcs.status()`가 항상 dirty(`cleanDiff: false`)로 잡힘 | 플러그인이 쓰는 `logs/*.jsonl`이 추적되지 않은 파일로 `git status`에 잡힘 ([V2-34](../../../examples/opencode-v2/34-combined-pr-gate-worktree/)) | `.gitignore`에 `logs/` 추가 + 플러그인의 status 필터에서 `logs/` 접두사 제외 |

---

## 실전 디버깅 레시피 6선 (복사-실행 진단)

표만 보고 원인이 바로 좁혀지지 않을 때 아래 여섯 가지 명령을 순서대로 실행하면 대부분 1분 안에 결정적 증거가 나옵니다.

### 레시피 1: 모노레포 5계층 설정 충돌 추적 (`V2-15`)

```bash
# 어느 파일이 몇 번째로 로드되어 권한·모델을 덮어썼는지 한눈에 출력
opencode --standalone debug config | python3 -c '
import sys, json
for i, src in enumerate(json.load(sys.stdin), 1):
    print(f"[{i}] {src.get(\"path\", \"<OPENCODE_CONFIG_CONTENT inline>\")}")
'
```

### 레시피 2: `opencode serve` 401 vs 200 vs SPA HTML 1초 판별 (`V2-16`)

```bash
# 1) /api/ 빠뜨린 경로 → 200 OK 지만 HTML(SPA)이 나오면 잘못된 엔드포인트
curl -s -i http://127.0.0.1:4096/session | head -n 6
# 2) 인증 누락 → 401 UnauthorizedError
curl -s -i http://127.0.0.1:4096/api/info | head -n 6
# 3) 정상 Basic Auth → 200 OK + JSON
curl -s -u "opencode:${OPENCODE_PASSWORD}" http://127.0.0.1:4096/api/info
```

### 레시피 3: 로컬 stdio MCP 서버의 stdout 오염 1초 감별 (`V2-25`)

```bash
# 첫 줄이 순수 {"jsonrpc":"2.0",...}가 아니면 stdout 오염(배너·print)이 원인!
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"probe","version":"1"}}}\n' \
  | python3 server.py 2>/tmp/mcp-stderr.log | head -n 3
cat /tmp/mcp-stderr.log
```

### 레시피 4: 플러그인 무음 실패(v1 fail-open / `ctx.options` 단일 파일) 즉시 포착 (`V2-30` · `V2-31`)

```bash
# 서버 로그를 터미널로 끌어내려면 반드시 --standalone + 소문자 --log-level warn!
opencode --standalone --print-logs --log-level warn run --auto "ping" 2>&1 \
  | grep -E "PluginModule|configured plugin|malformed|SchemaError"
```

정상이라면 경고 0건이어야 합니다. `Missing key at ["default"]`가 뜨면 v1 레거시 플러그인, `configured plugin path must be a directory`가 뜨면 `plugins[].package`에 단일 `.ts` 파일을 넣은 것입니다.

### 레시피 5: `--worktree` detached HEAD 및 `git status` 오염 확인 (`V2-27` · `V2-34`)

```bash
git rev-parse --abbrev-ref HEAD    # "HEAD"가 나오면 detached HEAD → ctx.vcs.base() 호출 금지!
test -f .git && echo "linked worktree" || echo "main repo"
git status --short                 # logs/*.jsonl이 ??로 잡히면 .gitignore에 logs/ 추가
```

### 레시피 6: 모델이 멈추거나 응답하지 않을 때 (`run` 진단)

1. 화면에 아무것도 안 나오고 멈추면 `Ctrl+C`로 중단한 뒤 서버 로그와 함께 재실행합니다.
   ```bash
   opencode --standalone --print-logs --log-level error run --auto "안녕"
   ```
2. `Free usage limit reached` 또는 `429`가 나오면 모델 한도 초과이므로 `-m <provider/model>`로 다른 모델을 지정하거나 로컬 `FakeLLM` 기반 `check.py`로 로직을 먼저 검증합니다.
3. 입력을 기다리며 멈춘 것처럼 보이면 파이프(`echo ... | opencode run`)나 TTY 대기 상태를 확인하고, 원격/로컬 MCP 서버 중 하나가 `broken_stdout`처럼 30초 타임아웃을 끌고 있지 않은지 `opencode --standalone debug config`에서 `"disabled": true`로 서버를 하나씩 끄며 좁혀 갑니다.
4. 장기 실행 중인 공유 백그라운드 서비스가 느려지거나 메모리가 과도하게 늘어나면 아래 명령으로 로그와 힙 스냅샷을 확보한 뒤 재시작합니다.
   ```bash
   opencode debug paths log           # 서버 로그 디렉터리 위치 확인
   opencode debug heap-dump           # 실행 중인 서버의 힙 스냅샷 경로 출력
   opencode service restart           # 공유 서비스 깨끗하게 재시작
   ```

---

## Windows / WSL 실전 주의사항

- **한글 깨짐(cp949)**: 한국어 Windows에서 Python MCP 서버나 스킬 스크립트 출력의 한글이 깨지면 스크립트 첫머리에 `sys.stdout.reconfigure(encoding="utf-8")`과 `sys.stderr.reconfigure(encoding="utf-8")`을 추가합니다.
- **SQLite 읽기 전용 URI**: Windows 드라이브 문자(`C:\...`)와 공백 경로에서도 깨지지 않도록 `f"file:{path}?mode=ro"` 대신 **`f"{path.resolve().as_uri()}?mode=ro"`**를 사용하세요([V2-23](../../../examples/opencode-v2/23-mcp-sqlite-and-cli-wrapper/)).
- **경로 구분자 (`/` vs `\`)**: `.env` 가드 등 파일명 검사 플러그인에서는 `path.win32.basename(target)`을 쓰면 Linux와 Windows 경로 구분자를 한 번에 처리할 수 있습니다.
- **`python` vs `python3`**: Linux/WSL은 `python3`, Windows는 `python`만 있는 경우가 많습니다. `SKILL.md`에 대체 명령을 안내하고, 팀 공통 환경에서는 프로젝트 `.venv` 경로를 명시하세요.
- **WSL과 `opencode pair` / `opencode serve`**: WSL 안에서 띄운 `serve`를 Windows 브라우저에서 열 때는 `--hostname 127.0.0.1` 포트 포워딩을 활용하고, WSL 데스크톱 알림은 Windows 토스트로 직접 전달되지 않음을 감안하세요.

---

## 문제 해결에 자주 쓰는 환경 변수 치트시트

| 환경 변수 | 역할 | 실무 주의사항 |
|---|---|---|
| `OPENCODE_CONFIG` | 외부 설정 JSONC 파일 경로 | 5계층 중 **2위** — 프로젝트 설정보다 약함 ([V2-15](../../../examples/opencode-v2/15-config-variables-and-precedence/)) |
| `OPENCODE_CONFIG_CONTENT` | 인라인 JSON 설정 문자열 | 5계층 중 **5위(최상위)** — CI 강제 정책·테스트 오버라이드용 |
| `OPENCODE_SERVER_PASSWORD` | `opencode serve` 고정 비밀번호 | 지정 시 stdout의 자동 생성 비밀번호 줄 생략 ([V2-16](../../../examples/opencode-v2/16-serve-and-http-api/)) |
| `OPENCODE_PASSWORD` | `opencode api` / `run --server` 클라이언트 비밀번호 | `OPENCODE_SERVER_PASSWORD`도 폴백으로 인식됨 |
| `OPENCODE_DISABLE_AUTOUPDATE` | 자동 업데이트 비활성화 (`1`) | 세미나·CI·사내 고정 버전 환경에서 권장 |
| `XDG_CONFIG_HOME` / `XDG_DATA_HOME` / `XDG_CACHE_HOME` / `XDG_STATE_HOME` | 설정·DB·워크트리·캐시·로그 격리 경로 | `--standalone`과 조합해 완전 격리 테스트 환경 구성 |

---

## 에러 문자열 빠른 색인 (`v2.6.7` 실측 원문)

터미널이나 로그에 아래 원문이 찍혔다면 바로 해당 해결책으로 이동하세요.

| 에러 원문 (일부) | 즉시 원인 · 해결 요약 |
|---|---|
| `SchemaError(Missing key at ["default"])` | v1 함수 export 플러그인 fail-open → `export default Plugin.define(...)` 전환 ([V2-31](../../../examples/opencode-v2/31-plugin-v1-to-v2-porting/)) |
| `SchemaError(Missing key at ["mode"])` | `ctx.vcs.diff()` 인자 누락 → `{ mode: "working" \| "branch" }` 전달 ([V2-27](../../../examples/opencode-v2/27-plugin-vcs-branch-guard/)) |
| `SchemaError(Missing key at ["projectID"])` | `ctx.worktree.list()` 인자 누락 → `{ projectID: ctx.location.project.id }` 전달 ([V2-34](../../../examples/opencode-v2/34-combined-pr-gate-worktree/)) |
| `SchemaError(Missing key at ["value"])` | `instructions.entry.put()` 키 오타(`content`→`value`) 수정 ([V2-29](../../../examples/opencode-v2/29-plugin-session-instructions-and-compaction/)) |
| `Vcs.DiffError: Choose a review base` | detached HEAD(`--worktree`)·업스트림 없는 브랜치에서 `ctx.vcs.base()` 호출 → `status()`/`diff({ mode: "working" })` 사용 ([V2-34](../../../examples/opencode-v2/34-combined-pr-gate-worktree/)) |
| `configured plugin path must be a directory` | `plugins[].package`에 단일 `.ts` 파일 지정 → `package.json` 디렉터리로 변경 ([V2-30](../../../examples/opencode-v2/30-plugin-dangerous-commands-and-options/)) |
| `skipped malformed recognized value` | `plugins`에 튜플/맵 문법 사용 → `{ "package": "...", "options": {...} }` 형식 사용 ([V2-30](../../../examples/opencode-v2/30-plugin-dangerous-commands-and-options/)) |
| `Tool result declared output without an output schema` | 커스텀 도구 반환에 `output` 포함 시 도구 정의에 `output` JSON Schema 추가 ([V2-11](../../../examples/opencode-v2/11-plugin-custom-tool/)) |
| `Unable to load skill <id>` | `reg.remove()` 또는 `policies` `skill.use: deny`로 레지스트리에서 제외된 스킬 ([V2-22](../../../examples/opencode-v2/22-skill-dynamic-transform/)) |
| `Permission denied: skill` / `permission.rejected` | `permissions` `deny` 또는 비대화형 `--auto` 없는 `ask` 거절 ([V2-21](../../../examples/opencode-v2/21-skill-description-and-permissions/)) |

---

## 로그 · 설정 · 세션을 외부에 공유하기 전 보안 체크리스트

장애 제보나 팀 공유 전에 아래 다섯 가지를 반드시 확인하세요.

- [ ] **세션 JSON 공유**: 항상 `opencode session export --sanitize <SESSION_ID>` 옵션을 사용해 민감 정보를 마스킹했는가? ([V2-17](../../../examples/opencode-v2/17-session-lifecycle-and-fork/))
- [ ] **`debug config` 출력 공유**: `provider.*.options.apiKey`는 `"***"`로 가려지지만, 일반 필드나 `headers`, `environment`에 치환된 값이 그대로 보일 수 있으므로 출력 전문을 훑어보았는가? ([V2-15](../../../examples/opencode-v2/15-config-variables-and-precedence/))
- [ ] **감사 로그 점검**: 플러그인 `logs/audit.jsonl`에 파일 본문(`content`)이나 도구 출력 원문 대신 길이·메타데이터만 기록하고 있는가? ([V2-08](../../../examples/opencode-v2/08-plugin-audit-shell/), [V2-33](../../../examples/opencode-v2/33-combined-incident-response/))
- [ ] **`opencode serve` 비밀번호**: 터미널 캡처에 `server password <토큰>` 줄이나 `Authorization: Basic ...` 헤더가 찍히지 않았는가? ([V2-16](../../../examples/opencode-v2/16-serve-and-http-api/))
- [ ] **테스트 픽스처 커밋**: 예제·테스트 코드에 실제 벤더 접두어(`ghp_`, `AKIA`, `sk-`)를 완성형으로 커밋하지 않고 `FAKE_TOK_` 형태나 런타임 문자열 조립을 사용했는가? ([V2-20](../../../examples/opencode-v2/20-skill-log-analysis-and-secret-scan/))
