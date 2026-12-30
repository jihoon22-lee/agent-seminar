# 1. 공유 백그라운드 서비스, 설정 계층, 정책과 세션 수명주기

이 문서는 OpenCode v2(`2.6.7`)의 실행 토폴로지(`service` / `--standalone` / `serve` / `--worktree`), HTTP API 인증, 실측 검증한 5계층 설정 우선순위와 변수 치환, `{ action, resource, effect }` 정책 모델, 커스텀 에이전트·명령, 세션 수명주기, 그리고 비동기 `subagent` 위임까지 플랫폼의 뼈대를 전부 다룹니다.
모든 동작은 **opencode v2.6.7** 바이너리에서 직접 검증했습니다.

관련 예제: [V2-02 설정 계층·정책](../../../examples/opencode-v2/02-config-layers-policy/) · [V2-03 `--standalone`·`--worktree`](../../../examples/opencode-v2/03-standalone-worktree/) · [V2-13 커스텀 에이전트·명령](../../../examples/opencode-v2/13-custom-agents-and-commands/) · [V2-15 변수 치환·5계층 우선순위](../../../examples/opencode-v2/15-config-variables-and-precedence/) · [V2-16 `serve`·HTTP API](../../../examples/opencode-v2/16-serve-and-http-api/) · [V2-17 세션 수명주기·`--fork`](../../../examples/opencode-v2/17-session-lifecycle-and-fork/) · [V2-18 `subagent` 위임·격리](../../../examples/opencode-v2/18-subagent-delegation-and-isolation/)

---

## 공유 백그라운드 서비스 vs `--standalone` vs `--server`

OpenCode v2의 모든 CLI 명령은 세 가지 서버 연결 모드 중 하나로 동작합니다.

| 모드 | 플래그 / 명령 | 언제 쓰나 | 주의사항 |
|---|---|---|---|
| **공유 백그라운드 서비스** (기본) | `opencode ...` (`opencode service start`) | 일상 개발. 여러 터미널·웹·IDE에서 세션과 MCP 커넥션 풀 공유 | 개인 설정·세션 DB를 공유하므로 테스트·CI에는 부적합 |
| **프라이빗 단독 서버** | `--standalone` | CI, 자동 검증(`check.py`), 격리 실험, `--print-logs`로 서버 로그 확인 | 명령 종료 시 임시 서버도 정리됨. `debug paths`에는 사용 불가 |
| **원격·명시적 서버 접속** | `--server <URL>` | 팀 공용 `opencode serve` 또는 별도 띄운 로컬 서버 접속 | `--standalone`과 상호 배타적 (`OPENCODE_PASSWORD` 필요) |

### 백그라운드 서비스 제어 및 멀티 클라이언트 CLI

```bash
# 공유 백그라운드 서비스 수명주기 관리
opencode service start
opencode service status
opencode service restart
opencode service stop
opencode service get                 # 서비스 설정 조회 (set / unset 지원)

# 설정·스킬·에이전트 즉시 리로드 (TUI 안에서는 /reload)
opencode reload

# 멀티 클라이언트 확장 명령
opencode pair                        # 브라우저/앱 연결용 일회용 페어링 링크 발급
opencode machine add / list / remove # 원격 머신 워커 관리
opencode acp                         # IDE/에디터 연동용 Agent Client Protocol 서버
opencode mini                        # 경량 대화형 터미널 인터페이스
```

### 실시간 핫리로드(Live Hot-Reload)

v2 서버는 프로젝트와 전역 설정 폴더를 파일 감시(inotify)합니다. `opencode.jsonc`, `.opencode/skills/*/SKILL.md`, `.opencode/agents/*.md`, `.opencode/commands/*.md`를 저장하면 세션을 재시작하지 않아도 다음 턴에 변경이 반영됩니다. 외부 스크립트나 `git pull` 직후 반영을 보장하고 싶으면 `opencode reload`(또는 TUI `/reload`)를 호출하세요.

---

## `opencode serve` 백엔드 서버와 HTTP API (`V2-16`)

팀 공용 서버, 자동화 웹훅, 자체 대시보드를 붙일 때는 `opencode serve`를 직접 기동합니다. [V2-16](../../../examples/opencode-v2/16-serve-and-http-api/)에서 10개 항목으로 검증한 핵심 규칙은 다음과 같습니다.

### 1. 기동과 HTTP Basic 인증 규칙

- **비밀번호 자동 생성(기본)**: `OPENCODE_SERVER_PASSWORD`를 지정하지 않고 `opencode serve --hostname 127.0.0.1 --port 0`을 띄우면 stdout 첫 줄에 리슨 주소, 둘째 줄에 랜덤 비밀번호를 출력합니다.
  ```text
  server listening on http://127.0.0.1:41823
  server password <자동-생성-토큰>
  ```
- **고정 비밀번호 지정**: `OPENCODE_SERVER_PASSWORD`를 미리 환경 변수로 주면 그 값을 사용하고, 비밀번호 노출을 막기 위해 stdout 둘째 줄을 생략합니다.
- **HTTP Basic Auth 강제**: 모든 `/api/*`와 `/openapi.json` 요청은 사용자 이름 **`opencode`**, 비밀번호는 위 토큰(`Authorization: Basic base64("opencode:<password>")`)이 필요합니다. 인증 헤더가 없거나 비밀번호가 틀리면 `401 UnauthorizedError`로 거부됩니다.

```bash
# 터미널 1: 로컬 루프백에 고정 비밀번호로 서버 기동
OPENCODE_SERVER_PASSWORD=demo-pass opencode serve --hostname 127.0.0.1 --port 4096

# 터미널 2: curl 및 opencode CLI로 검증
curl -i http://127.0.0.1:4096/api/info                                  # → 401 UnauthorizedError
curl -s -u opencode:demo-pass http://127.0.0.1:4096/api/info            # → 200 OK {version, pid, urls}
curl -s -u opencode:demo-pass http://127.0.0.1:4096/openapi.json        # → OpenAPI 3.1.0 명세

# opencode api / run --server (OPENCODE_PASSWORD 또는 OPENCODE_SERVER_PASSWORD 사용)
OPENCODE_PASSWORD=demo-pass opencode api --server http://127.0.0.1:4096 GET /api/info
OPENCODE_PASSWORD=demo-pass opencode run --server http://127.0.0.1:4096 "서버 연결 확인"
```

### 2. 실무 주의사항 3가지

1. **`/api/*` 접두사 vs SPA HTML 폴백**: `/session`이나 `/config`처럼 `/api/` 없이 호출하면 404가 아니라 웹 UI(SPA)의 `<!doctype html>`이 `200 OK`로 돌아옵니다. JSON REST 호출은 반드시 `/api/info`, `/api/session`, `/api/command`, `/api/skill` 등 `/api/*` 경로(또는 `/openapi.json`)를 사용하세요.
2. **`--server`와 `--standalone`은 상호 배타적**: 테스트 하네스(`OpenCodeV2Sandbox.opencode()`)처럼 기본으로 `--standalone`을 붙이는 래퍼에서 외부 `serve`에 붙을 때는 반드시 **`standalone=False`**를 넘겨야 합니다.
3. **`opencode api`의 OpenAPI 오퍼레이션 지원**: `opencode api --server <url> <METHOD> <PATH>`뿐 아니라 OpenAPI `operationId`, `-d/--data`, `-H/--header`, `--param key=value`도 직접 지원합니다. 외부 네트워크에 바인딩할 때는 `--hostname 127.0.0.1` 뒤에 TLS 리버스 프록시와 강력한 `OPENCODE_SERVER_PASSWORD`를 두세요.

---

## Git Worktree 병렬 격리 (`--worktree`, `V2-03` · `V2-34`)

`opencode run --worktree [이름]`은 현재 Git 저장소의 메인 작업 트리를 건드리지 않고, `$XDG_DATA_HOME/opencode/worktree/...` 아래에 독립된 Git worktree를 자동 생성해 세션을 실행합니다.

```bash
opencode run --standalone --worktree feature-exp --archived --format json \
  "src/billing.ts 리팩터링 초안 작성"
```

- **메인 작업 트리 무변경 보장**: 에이전트가 파일을 수정·삭제해도 원래 체크아웃된 `main` 작업 트리는 깨끗하게 유지됩니다([V2-03](../../../examples/opencode-v2/03-standalone-worktree/), [V2-34](../../../examples/opencode-v2/34-combined-pr-gate-worktree/)).
- **`--archived` + `--format json`**: CI·배치 자동화에서 세션 목록을 어지럽히지 않으면서 구조화된 JSONL 이벤트(`step_start`, `tool_use`, `text`, `step_finish`, `background_wait`)를 스트리밍 수집하는 표준 조합입니다.

> **실측 주의 — `--worktree`는 detached `HEAD` 상태로 체크아웃됩니다 (`V2-34`)**
> `v2.6.7`의 `--worktree <이름>`이 만든 작업 공간에서 `git rev-parse --abbrev-ref HEAD`를 실행하면 브랜치 이름이 아니라 `"HEAD"`가 나옵니다. 따라서 worktree 세션 안에서 플러그인이 `ctx.vcs.base()`를 호출하면 **`Vcs.DiffError: Choose a review base`** 예외가 발생합니다.
> - worktree 호환 변경 감지: `ctx.vcs.status()`와 `ctx.vcs.diff({ mode: "working" })`을 사용하세요.
> - linked worktree 판별: 작업 디렉터리의 `.git`이 디렉터리가 아닌 **파일**(`fs.statSync(path.join(dir, ".git")).isFile()`)인지 확인하는 방법이 가장 확실합니다.

---

## 정확한 5계층 설정 우선순위와 `cli.json` (`V2-15` · `V2-02`)

모노레포와 팀 환경에서는 여러 위치의 설정 파일이 겹칩니다. v2의 `opencode --standalone debug config`는 병합 결과 하나만 던져 주는 대신 **설정 소스 배열(`[{ directory, path?, document }, ...]`)**을 로드 순서대로 출력해 어느 층에서 어떤 값이 들어왔는지 투명하게 보여 줍니다.

### 5계층 로드 순서 (아래로 갈수록 높은 우선순위 — `V2-15` 실측 검증)

```text
  [1] 전역 사용자 설정          $XDG_CONFIG_HOME/opencode/opencode.jsonc   (최하위)
       ↓
  [2] OPENCODE_CONFIG          환경 변수가 가리키는 외부 JSONC 파일
       │                       ★ 주의: 프로젝트 설정보다 먼저 로드되어 프로젝트에 진다!
       ↓
  [3] 직접 opencode.jsonc      git 루트/opencode.jsonc → ... → 하위 패키지/opencode.jsonc
       ↓
  [4] .opencode/opencode.jsonc git 루트/.opencode/opencode.jsonc → ... → 하위/.opencode/opencode.jsonc
       │                       ★ 주의: 모든 직접 opencode.jsonc보다 나중에 로드된다!
       ↓
  [5] OPENCODE_CONFIG_CONTENT  환경 변수 속 인라인 JSON 문자열             (최상위, path 키 없음)
  ──────────────────────────────────────────────────────────────────────────────────
  [*] Managed 사내 정책         /etc/opencode/opencode.json (시스템 관리자 강제, 덮어쓰기 불가)
```

| 순위 | 소스 | `debug config` `path` | 실무 용도 및 핵심 주의점 |
|---|---|---|---|
| 1 | 전역 `~/.config/opencode/opencode.jsonc` | 전역 config 경로 | 개인 기본 모델, 전역 도구 설정 (TUI 설정은 `~/.config/opencode/cli.json`으로 분리) |
| 2 | `OPENCODE_CONFIG=/path/to/team.jsonc` | 지정 파일 경로 | 팀 공용 기본 프로파일. **프로젝트 설정보다 먼저 로드**되므로 프로젝트가 덮어씀 |
| 3 | 모든 직접 `opencode.jsonc` (root → cwd) | 각 폴더의 `opencode.jsonc` | 저장소 루트와 하위 패키지 기본 규칙 |
| 4 | 모든 `.opencode/opencode.jsonc` (root → cwd) | 각 폴더의 `.opencode/opencode.jsonc` | **중요**: 루트 `.opencode/opencode.jsonc`조차 하위 패키지 `packages/billing/opencode.jsonc`(직접 파일)보다 **나중에** 로드됨! |
| 5 | `OPENCODE_CONFIG_CONTENT='{"..."}'` | `path` 키 없음 (인라인 문서) | CI·테스트·임시 강제 차단용 최상위 계층 |

[V2-15](../../../examples/opencode-v2/15-config-variables-and-precedence/)는 `packages/billing` 하위 폴더에서 루트 직접 `opencode.jsonc`의 `deny`를 `.opencode/opencode.jsonc`의 `allow`가 역전하고, 다시 `OPENCODE_CONFIG_CONTENT`의 `deny`가 최우선으로 재차단하는 전체 계층 충돌 해소를 실제 바이너리로 증명합니다. 하위 패키지에서 `debug config`를 실행하면 소스 배열이 정확히 5계층 순서로 찍힙니다.

```json
[
  { "path": ".../xdg-config/opencode/opencode.jsonc", "document": { "...": "1계층 전역" } },
  { "path": ".../team-overlay.jsonc",                 "document": { "...": "2계층 OPENCODE_CONFIG" } },
  { "path": ".../opencode.jsonc",                     "document": { "...": "3계층 루트 직접" } },
  { "path": ".../packages/billing/opencode.jsonc",    "document": { "...": "3계층 하위 직접" } },
  { "path": ".../.opencode/opencode.jsonc",           "document": { "...": "4계층 루트 .opencode" } },
  { "path": ".../packages/billing/.opencode/opencode.jsonc", "document": { "...": "4계층 하위 .opencode" } },
  { "document": { "...": "5계층 OPENCODE_CONFIG_CONTENT (path 키 없음)" } }
]
```

> **모노레포 실무 팁**: 한 저장소 안에 직접 `opencode.jsonc`와 `.opencode/opencode.jsonc`를 혼용하면 3계층과 4계층의 우선순위 때문에 하위 패키지의 직접 `opencode.jsonc`가 루트의 `.opencode/opencode.jsonc`에 덮어써지는 혼란이 생깁니다. 팀 규칙으로 **둘 중 한 위치만 통일**해서 사용하세요.

---

## 변수 치환(`{env:VAR}`, `{file:./rel}`)과 시크릿 마스킹 (`V2-15`)

비밀 키나 환경별 URL은 JSONC 파일에 절대 하드코딩하지 않고 두 가지 치환 문법을 씁니다.

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "provider": {
    "internal": {
      "options": {
        "baseURL": "{env:INTERNAL_LLM_BASE_URL}",
        "apiKey": "{file:./snippets/api-key.txt}"
      }
    }
  }
}
```

- **`{env:VAR}`**: 실행 셸의 환경 변수 `VAR` 값으로 치환됩니다. 변수가 설정되어 있지 않으면 크래시하지 않고 **빈 문자열 `""`**로 치환됩니다. (`${VAR}` 셸 문법은 치환되지 않습니다.)
- **`{file:./relative/path}`**: opencode를 실행한 폴더가 아니라 **해당 `opencode.jsonc` 파일이 위치한 디렉터리 기준 상대 경로** 파일을 읽어 치환하며, 파일 끝 개행 문자(`\n`)를 자동으로 제거합니다. v1과 달리 파일이 없어도 `debug config`가 크래시하지 않고 `""`로 처리됩니다.
- **`apiKey` 자동 마스킹**: `provider.<id>.options.apiKey`에 `{file:...}`나 `{env:...}`를 쓰면 `opencode debug config` 출력에서는 **`"***"`**로 가려집니다. 단, 실제 LLM HTTP 요청 헤더에는 파일/환경 변수의 원문 키가 정상 전달됩니다([V2-15](../../../examples/opencode-v2/15-config-variables-and-precedence/)에서 `FakeLLM` 요청 헤더로 실증). 반대로 `apiKey`가 아닌 일반 필드에 `{file:...}`를 쓰면 치환된 문자열이 그대로 출력되므로 공유 전 `debug config` 결과를 확인하세요.

---

## `{ action, resource, effect }` 정책 모델 (`V2-02`)

v2 권한 모델은 객체 중첩 대신 순서가 명확한 **`permissions` 규칙 배열**을 사용합니다.

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "permissions": [
    { "action": "shell", "resource": "*", "effect": "allow" },
    { "action": "shell", "resource": "git push*", "effect": "deny" },
    { "action": "read", "resource": "*.secret", "effect": "deny" },
    { "action": "experimental.server.pair", "resource": "*", "effect": "deny" }
  ]
}
```

### 핵심 평가 규칙

1. **마지막 일치가 이긴다 (Last-Match-Wins)**: 배열을 위에서 아래로 평가하며 조건에 맞는 **마지막 규칙**이 최종 결정됩니다. 항상 넓은 규칙(`"resource": "*"`)을 앞에 두고, 구체적인 예외 규칙(`"git push*"`, `"*.env.example"`)을 뒤에 배치하세요.
2. **세 가지 `effect`**:
   - `"allow"`: 묻지 않고 즉시 실행
   - `"ask"`: TUI에서는 사용자에게 승인 요청. 비대화형 `opencode run`에서는 `--auto`가 없으면 자동 거절(`permission.rejected`), `--auto`가 있으면 자동 승인
   - `"deny"`: **`--auto`를 켜도 절대 차단**. `resource: "*"`로 도구를 전면 `deny`하면 해당 도구는 LLM에 보내는 `tools` 스키마 목록에서도 아예 제거됩니다([V2-18](../../../examples/opencode-v2/18-subagent-delegation-and-isolation/), [V2-24](../../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/)).
3. **`permissions` vs `policies`**: `permissions`는 에이전트별 도구 실행·노출 권한 평가 단계에서 동작합니다. 반면 `policies`는 레지스트리 자체 수준에서 동작하며, 예를 들어 `policies: [{ "action": "skill.use", "resource": "deprecated-*", "effect": "deny" }]`를 걸면 스킬이 `ctx.skill.list()`와 모델 시야 모두에서 완전히 제외됩니다([V2-22](../../../examples/opencode-v2/22-skill-dynamic-transform/)).
4. **기본 `Build` 에이전트와 `external_directory` 주의**: `opencode --standalone debug agents`를 실행하면 기본 내장 에이전트 7종(`Build`, `Plan`, `Explore`, `General`, `Compaction`, `Summary`, `Title`)의 최종 규칙이 나옵니다. 기본 `Build`에는 `read *.env = ask`, `*.env.example = allow`, `browser = deny`가 포함되어 있으며, **`external_directory` 접근은 기본 허용**입니다. 민감한 모노레포·사내 환경에서는 명시적 `deny` 규칙과 플러그인 경로 가드([V2-07](../../../examples/opencode-v2/07-plugin-define-guard/), [V2-33](../../../examples/opencode-v2/33-combined-incident-response/))를 함께 두어야 합니다.

---

## 커스텀 에이전트, 커스텀 명령과 내장 명령 (`V2-13`)

### 1. 마크다운 기반 커스텀 에이전트 (`.opencode/agents/<name>.md`)

YAML 프론트매터에 역할·모드·권한을 선언하고 본문에 시스템 지시문을 적으면 즉시 새 에이전트가 등록됩니다.

```markdown
---
name: Reviewer
description: 읽기 전용 코드 리뷰 에이전트. 파일 수정과 셸 실행을 차단한다.
mode: primary
permissions:
  - action: "*"
    resource: "*"
    effect: allow
  - action: write
    resource: "*"
    effect: deny
  - action: edit
    resource: "*"
    effect: deny
  - action: shell
    resource: "*"
    effect: deny
---
당신은 팀의 읽기 전용 코드 리뷰 에이전트입니다. 코드를 수정하지 말고 리뷰 소견만 제시하세요.
```

- `mode: primary`: 사용자가 `opencode run --agent Reviewer` 또는 TUI 전환으로 최상위 세션을 직접 열 수 있습니다([V2-13](../../../examples/opencode-v2/13-custom-agents-and-commands/), [V2-33](../../../examples/opencode-v2/33-combined-incident-response/), [V2-34](../../../examples/opencode-v2/34-combined-pr-gate-worktree/)).
- `mode: subagent`: 주 에이전트의 `subagent` 도구 `Available subagents:` 목록에 자동 등재되어 백그라운드 위임 전용으로 쓰입니다([V2-18](../../../examples/opencode-v2/18-subagent-delegation-and-isolation/)).

### 2. 커스텀 명령 (`.opencode/commands/<name>.md`)과 내장 명령

```markdown
---
description: 변경 사항의 보안·성능 리스크를 3줄로 점검
---
다음 대상에 대해 보안·성능·롤백 리스크를 3줄로 요약하세요: $ARGUMENTS
```

저장 즉시 핫리로드되어 TUI에서 `/triage src/billing.ts`처럼 호출하거나, HTTP API `POST /api/session/{id}/command`·플러그인 `ctx.session.command()`로 실행할 수 있습니다. (v1의 `opencode run --command` 플래그는 v2.6.7에서 제거되었습니다.)

v2에는 자주 쓰는 워크플로우를 위한 **4가지 내장 슬래시 명령**도 기본 포함됩니다.

| 내장 명령 | 역할 |
|---|---|
| `/init` | 현재 저장소 구조를 분석해 `AGENTS.md` 프로젝트 지침 초안 생성 |
| `/review` | 현재 작업 트리·브랜치 변경 사항에 대한 구조화된 코드 리뷰 수행 |
| `/goal` | 장기 목표(Goal)와 단계별 완료 조건을 세션에 설정해 추적 |
| `/automation` | 반복 작업·트리거 기반 자동화 규칙 생성 및 관리 (`ctx.experimental.automation` 연동) |

### 3. 스킬 vs 커스텀 명령 vs 커스텀 에이전트 선택 기준

| 구분 | 언제 쓰나 | 호출 주체 | 권한 변경 가능 여부 |
|---|---|---|---|
| **스킬** (`.opencode/skills/`) | 필요할 때 모델이 스스로 꺼내 보는 업무 매뉴얼·체크리스트·스크립트 | 모델 자율 선택 또는 사용자 지명 | 불가 (호출한 에이전트 권한 따름) |
| **커스텀 명령** (`.opencode/commands/`) | 사람이 정확한 시점에 `/이름 인자`로 주입하는 프롬프트 템플릿 | 사람(TUI) / API / 플러그인 | 불가 |
| **커스텀 에이전트** (`.opencode/agents/`) | 역할별 **전용 권한 경계**(`write`/`shell` 전면 차단 등)와 페르소나 부여 | `--agent` 선택 또는 `subagent` 위임 | **가능** (선언적 `permissions` 격리) |

---

## 세션 수명주기 관리와 사용량 통계 (`V2-17`)

실무에서 세션은 일회성 질문으로 끝나지 않고 첨부 → 이어가기 → 분기 실험 → 내보내기 → 통계 → 정리의 주기를 거칩니다.

```bash
# 1. 제목과 로컬 컨텍스트 파일을 붙여 비아카이브 세션 생성
opencode --standalone run --title "Release Audit" --file sample-context.txt "핵심 배포 조건 요약"

# 2. 프로젝트 최상위 세션 목록 조회 (최신순 JSON)
opencode --standalone session list --format json

# 3. 직전 비아카이브 세션 이어가기 (-c) 또는 특정 ID 지정 (-s)
opencode --standalone run --continue "롤백 기준도 한 줄로 제안해줘"
opencode --standalone run --session <SESSION_ID> "추가 점검 항목은?"

# 4. 원본 세션을 건드리지 않고 대화 이력 전체를 복제한 독립 분기(fork) 생성
opencode --standalone run --session <SESSION_ID> --fork "카나리 비율을 5%로 낮추면?"

# 5. 백업·공유용 JSON 내보내기 (외부 공유 시 --sanitize로 민감정보 마스킹!)
opencode --standalone session export --sanitize <SESSION_ID> > session.json
opencode --standalone session import session.json

# 6. 프로젝트별 토큰·도구 성공률·모델 사용량 JSON 집계
opencode --standalone stats --json --project . --all --full

# 7. 세션 정리 (하위 subagent 자식 세션은 함께 삭제, 독립 --fork 형제 세션은 보존!)
opencode --standalone session delete <SESSION_ID>
```

### 실측 주의사항 (`V2-17` · `V2-34`)

1. **`--archived`의 `session list` vs `--continue` 동작 차이**: `--archived`는 세션 메타데이터에 `info.time.archived` 타임스탬프를 찍어 TUI 목록과 `--continue` 자동 선택에서는 확실히 건너뜁니다. 그러나 **`v2.6.7`의 `opencode session list --format json` 출력에는 아카이브 세션도 함께 표시**되며, `opencode stats --json`에도 정상 집계됩니다(CI 비용·도구 신뢰성 추적에 유용).
2. **`--fork`는 자식(child)이 아니라 독립 형제 세션**: `<원본 제목> (fork #1)`으로 생성되며, 원본을 `session delete`로 삭제해도 분기 세션은 지워지지 않습니다.
3. **`--file` 첨부 크기 주의**: `--file` 내용은 프롬프트에 통째로 실리므로 대용량 로그 대신 핵심 발췌만 넘기고, 큰 파일 탐색은 에이전트의 `read`/`grep` 도구에 맡기세요.
4. **프로젝트 범위 필터링**: `opencode session list`는 현재 작업 디렉터리의 프로젝트 ID에 속한 세션만 표시합니다.

### `opencode stats --json` 출력 구조 (`V2-17` · `V2-34`)

CI 파이프라인이나 팀 주간 리포트에서 비용·도구 실패율을 자동 수집할 때는 `opencode --standalone stats --json --project . --all --full`을 사용합니다.

```json
{
  "sessions": 3,
  "subagents": 0,
  "prompts": 4,
  "steps": 11,
  "tokens": { "input": 14200, "output": 1850 },
  "models": { "fake/echo": { "calls": 11, "tokens": { "...": "..." } } },
  "tools": {
    "totals": { "calls": 9, "failed": 3 },
    "usage": { "skill": { "...": "..." }, "read": { "...": "..." }, "write": { "...": "..." } }
  }
}
```

---

## 비동기 `subagent` 위임과 스키마 수준 권한 격리 (`V2-18`)

v1의 `task` 도구는 v2에서 **`subagent`** 도구로 개편되면서 **비동기 백그라운드 실행**과 **이중 권한 격리**를 갖추었습니다.

```text
부모(Build)                     opencode v2 런타임                    자식(auditor, 읽기 전용)
   |-- subagent(agent=auditor) --->|                                         |
   |<-- 즉시 반환 (sessionID) -----|--- 새 자식 세션 기동 (write/shell 제거)->|
   |-- "위임 완료, 대기" (턴 종료)->|  (JSONL: background_wait 이벤트)        |-- read(config-audit.yaml)
   |                               |<-- 감사 보고서 완료 --------------------|
   |<-- <background-result> -------|                                         |
   |-- 최종 요약 응답 (종료) ----->|                                         |
```

- **인자 스키마**: 필수 `agent`, `description`, `prompt` + 선택 `sessionID`(기존 자식 세션 재개), `model`.
- **비동기 위임 패턴**: `subagent` 호출은 자식이 끝날 때까지 블로킹하지 않고 즉시 `sessionID`를 돌려줍니다. 부모는 폴링하거나 `sleep`하지 않고 독립 작업을 이어가거나 응답을 마치면, 런타임이 `background_wait` 상태로 대기하다가 완료 시 `<background-result kind="subagent" state="completed">` 메시지로 부모를 자동 깨웁니다.
- **이중 권한 격리 (`V2-18` 실증)**: `.opencode/agents/auditor.md`에서 `write`/`edit`/`shell`을 `resource: "*"`로 `deny`하면, ① **스키마 수준**: 자식 세션의 LLM 요청 `tools` 배열에서 세 도구가 완전히 제거되고, ② **실행 수준**: 모델이 도구 이름을 추측해 강제 호출해도 `No tool named "..."` 오류로 차단됩니다.
- **컨텍스트 독립성**: 새 `sessionID` 없이 띄운 자식 세션은 부모 대화를 보지 못하므로 `prompt`에 파일 경로와 기대 출력 형식을 구체적으로 적어 넘겨야 합니다.

```markdown
<!-- .opencode/agents/auditor.md (V2-18 실증) -->
---
name: auditor
description: 읽기 전용 보안·설정 감사 서브에이전트. write/edit/shell을 차단한다.
mode: subagent
permissions:
  - action: "*"
    resource: "*"
    effect: allow
  - action: write
    resource: "*"
    effect: deny
  - action: edit
    resource: "*"
    effect: deny
  - action: shell
    resource: "*"
    effect: deny
---
대상 파일을 read/glob/grep으로만 조사하고 발견한 취약점을 심각도별로 요약해 반환하세요.
```

---

## `opencode debug` 4개 서브커맨드 총정리

v2.6.7의 `opencode debug`는 네 가지 진단 도구를 제공합니다(v1의 `debug skill`은 제거됨).

| 명령 | 출력 내용 | `--standalone` 사용 |
|---|---|---|
| `opencode --standalone debug config` | 로드된 설정 소스 배열(`directory`, `path`, `document`)과 정규화·변수 치환·`apiKey` 마스킹 결과 | 권장 (개인 서비스와 격리) |
| `opencode --standalone debug agents` | 내장 7종 + 커스텀 에이전트의 `mode`, `permissions` 최종 규칙 배열 | 권장 |
| `opencode debug paths [name]` | `config`, `data`, `cache`, `state`, `log`, `db` 등 전역 경로 조회 | **사용 불가!** (`--standalone`을 붙이면 오류 발생 — `V2-15` 실증) |
| `opencode debug heap-dump` | 실행 중인 서버의 V8/Bun 힙 스냅샷을 저장하고 파일 경로 출력 | 서버 메모리 누수 진단용 |

다음 장에서는 스킬의 점진적 공개, 크로스 하네스 경로, 스크립트 번들, `permissions` vs `disable-model-invocation`, 그리고 `ctx.skill.transform`의 파이프라인 실행 순서를 자세히 다룹니다. → [2. 스킬](02-skills.md)
