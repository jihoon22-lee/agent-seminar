# 3. MCP v2: `mcp.servers`, Code Mode(`execute`), 원격 재연결 및 동적 변환

이 문서는 OpenCode v2(`2.6.7`)의 MCP 설정 스키마(`mcp.servers`), 가장 큰 혁신인 **Code Mode (`execute` 도구)**의 동작 원리와 실측 토큰 절감 효과, 단일 턴 다중 MCP 교차 상관 분석, Streamable HTTP 원격 인증·재연결, `resources`와 `prompts` 개선점, 실전 장애 복구, `ctx.mcp.transform` 동적 제어, 그리고 서버 패키징 스펙트럼까지 전 과정을 다룹니다.
모든 내용은 **opencode v2.6.7** 바이너리에서 직접 검증했습니다.

관련 예제: [V2-05 로컬 MCP·Code Mode](../../../examples/opencode-v2/05-mcp-local-codemode/) · [V2-06 원격 HTTP·재연결](../../../examples/opencode-v2/06-mcp-remote-reconnect/) · [V2-23 SQLite + CLI 래퍼 교차 조인](../../../examples/opencode-v2/23-mcp-sqlite-and-cli-wrapper/) · [V2-24 Resources·Prompts·Direct Mode](../../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/) · [V2-25 MCP 장애 갤러리·복구](../../../examples/opencode-v2/25-mcp-pitfalls-and-recovery/) · [V2-26 `ctx.mcp.transform` 동적 등록](../../../examples/opencode-v2/26-mcp-dynamic-plugin-transform/) · [V2-32 세 가지 확장 비교](../../../examples/opencode-v2/32-combined-three-ways/)

---

## `mcp.servers` 설정 스키마와 CLI 관리

OpenCode v2에서는 MCP 서버가 `mcp.servers` 아래로 구조화되었습니다(v1의 `mcp.<name>`도 자동 정규화되지만 신규 설정은 `mcp.servers`를 사용합니다).

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      // 1) 로컬 stdio 서버 (기본 Code Mode)
      "glossary": {
        "type": "local",
        "command": ["python3", "server.py"],
        "environment": { "GLOSSARY_ENV": "{env:APP_ENV}" },
        "timeout": 10000
      },
      // 2) 소수 핵심 도구만 최상위 직접 노출 (Direct Mode)
      "ops_direct": {
        "type": "local",
        "command": ["python3", "ops_server.py"],
        "codemode": false
      },
      // 3) 비활성화 서버 — 반드시 disabled: true 사용!
      "legacy_off": {
        "type": "local",
        "command": ["python3", "legacy.py"],
        "disabled": true
      },
      // 4) 원격 Streamable HTTP 서버 (고정 토큰 인증 시 oauth: false 명시)
      "team": {
        "type": "remote",
        "url": "http://127.0.0.1:3927/mcp",
        "oauth": false,
        "headers": { "Authorization": "Bearer {env:TEAM_MCP_TOKEN}" }
      }
    }
  }
}
```

### 스키마 핵심 규칙 4가지 (`V2-24` · `V2-26` 실증)

1. **`"disabled": true` vs 무시되는 `"enabled": false`**: v1 습관대로 `"enabled": false`를 `mcp.servers.<name>`에 넣으면 v2.6.7이 **오류 없이 무시하고 서버를 계속 기동**합니다. 서버를 끄려면 반드시 **`"disabled": true`**를 써야 자식 프로세스가 뜨지 않으며 `ctx.mcp.list()`에 `status: "disabled"`로 나타납니다([V2-24](../../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/) 10번 테스트 실증).
2. **`"codemode": false` (Direct Mode)**: 기본값은 `true`(Code Mode)입니다. 도구가 1~3개뿐이고 모델이 `execute` 래핑 없이 최상위 도구로 바로 부르게 하고 싶을 때만 서버별로 `"codemode": false`를 지정합니다.
3. **`timeout` 정규화**: `opencode.jsonc`에서는 `"timeout": 10000`처럼 숫자(ms)를 적으면 내부적으로 `{ startup, catalog, execution }` 객체로 자동 정규화됩니다. 단, 플러그인 `ctx.mcp.transform`의 `reg.set()`에서는 정규화 이후 스키마를 검증하므로 숫자를 넘기면 `SchemaError`가 발생합니다(객체 또는 생략 필수).
4. **`protocol: "auto"`와 `server/discover` 프로브**: v2.6.7은 기본 `protocol: "auto"` 모드에서 `initialize` 직전에 `server/discover`(MCP 2026-07-28 확장 프로브)를 먼저 보냅니다. 직접 작성한 stdio 서버가 알 수 없는 메서드에 JSON-RPC `-32601 method not found`를 정상 반환하면 자동으로 `initialize`(`2025-11-25`)로 폴백합니다. 프로브 자체를 생략하려면 서버 설정에 `"protocol": "legacy"`를 지정할 수 있습니다.

### MCP 관리 CLI

```bash
opencode mcp add context7 --url https://mcp.context7.com/mcp
opencode mcp list                 # 공유 서비스 또는 워밍업된 서버의 실시간 상태(✓/✗/○) 조회
opencode mcp auth <server>        # OAuth 지원 원격 MCP 인증
opencode mcp logout <server>      # 저장된 OAuth 자격증명 삭제
```

### stdio 프로토콜 내부 동작 (v2.6.7 핸드셰이크)

MCP 서버는 마법 상자가 아니라 **표준 입력(`stdin`)으로 JSON-RPC 2.0 한 줄을 받고 표준 출력(`stdout`)으로 JSON 한 줄을 돌려주는 프로세스**입니다. v2.6.7 클라이언트가 로컬 stdio 서버와 주고받는 정확한 순서입니다([V2-24](../../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/), [V2-25](../../../examples/opencode-v2/25-mcp-pitfalls-and-recovery/) 실증).

```text
  opencode v2.6.7 (클라이언트)                     로컬 stdio MCP 서버
       │                                                  │
       ├── 1. server/discover (protocol: "auto" 프로브) ─→│
       │←── error -32601 (지원 안 하면 정상 JSON-RPC 오류)─┤
       ├── 2. initialize (protocolVersion: "2025-11-25")→│
       │←── result { protocolVersion, capabilities, ... }─┤
       ├── 3. notifications/initialized (id 없음 → 무응답)→│
       ├── 4. tools/list · resources/list · prompts/list →│
       │←── 도구·리소스·프롬프트 카탈로그 반환 ────────────┤
       ├── 5. tools/call (Code Mode execute 내부에서 호출)→│
       │←── result { content: [{ type: "text", ... }] } ──┤
```

- `id`가 없는 알림(`notifications/initialized`, `notifications/cancelled` 등)에는 **절대 응답하지 않고 조용히 무시**해야 합니다.
- 도메인 오류(없는 티켓, 잘못된 경로 등)는 프로세스를 종료하지 말고 `result: { isError: true, content: [{ type: "text", text: "..." }] }`로 반환해야 서버 연결과 세션이 유지됩니다.

---

## MCP Code Mode (`execute` 도구) 심층 해부

v1에서는 MCP 서버 5개만 붙여도 수십~수백 개의 도구 JSON 스키마가 매 모델 요청의 프롬프트를 가득 채웠습니다. **OpenCode v2.6.7은 기본적으로 모든 MCP 도구를 단 하나의 `execute` 도구 뒤로 집약(Code Mode)**합니다.

### 1. 실측 토큰·스키마 팽창 제로 (`V2-32`)

[V2-32](../../../examples/opencode-v2/32-combined-three-ways/)에서 실제 `opencode v2.6.7` + `FakeLLM`으로 LLM에 전송된 첫 요청의 `tools` 배열 크기와 개수를 측정한 결과는 다음과 같습니다.

| 방식 | LLM에 전송된 최상위 도구 수 | 전체 `tools` 스키마 크기 | 2개 릴리스 검증 소요 턴 |
|---|---|---|---|
| `(a) Skill-only` (MCP 서버 0개) | **12개** | **14,073자 (~14KB)** | 3턴 (`skill` + `shell` × 2) |
| `(b) MCP Code Mode` (`tickets` 서버 추가) | **12개 (+0)** | **14,073자 (+0B)** | **1턴** (단일 `execute` 배치) |
| `(c) Plugin Tool` (`codemode: false` 1개 추가) | 13개 (+1) | 14,365자 (+292B) | 2턴 (`release_validate` × 2) |

MCP 서버가 1개든 10개든, 도구가 6개든 80개든 모델에 매 턴 전달되는 최상위 도구 스키마 크기는 **12개 / ~14KB로 고정**됩니다!

### 2. 단일 턴 다중 MCP 교차 상관 분석 (`V2-23`)

Code Mode가 가장 빛나는 순간은 **서로 다른 두 MCP 서버의 데이터를 한 턴에 조인(Join)**할 때입니다. [V2-23](../../../examples/opencode-v2/23-mcp-sqlite-and-cli-wrapper/)은 두 로컬 MCP 서버를 조합합니다.

- **`tickets` (`tickets_mcp.py`)**: SQLite 장애 티켓 DB를 `f"{path.resolve().as_uri()}?mode=ro"` + `PRAGMA query_only = ON` 이중 읽기 전용 잠금, 파라미터 바인딩, 허용 컬럼 화이트리스트, 상한(`MAX_LIMIT=20`)으로 보호합니다. (`Path.as_uri()`를 써야 공백·한글·Windows 드라이브 경로에서 깨지지 않습니다.)
- **`lintcli` (`lint_cli_mcp.py`)**: 독립 정적 분석 CLI(`checker.py`)를 감싸면서 `shell=False`, `-` 시작 옵션 주입 차단 + `--` 구분자, `Path.resolve().relative_to()` 경로 탈출·심볼릭 링크 차단, 타임아웃(10초)을 강제합니다.

v1이라면 `검색 → 통계 → payment.py 스캔 → auth.py 스캔` 최소 4~5턴 왕복과 중간 원시 JSON 누적이 필요했지만, v2 Code Mode에서는 모델이 아래 JS 한 번으로 끝냅니다.

```js
// 모델이 execute 도구에 넘기는 단일 턴 JS 코드 (V2-23 실증)
const openTickets = JSON.parse(await tools.tickets.search_tickets({ status: "open", limit: 10 }));
const stats = JSON.parse(await tools.tickets.ticket_stats({ group_by: "severity" }));

const correlated = await Promise.all(
  openTickets.tickets.map(async (t) => {
    const lint = JSON.parse(await tools.lintcli.scan_file({ file: t.file_hint }));
    return { ticket_id: t.id, service: t.service, severity: t.severity, rules: lint.rules };
  })
);
return { total_open: openTickets.tickets.length, severity_counts: stats.counts, correlated };
```

모델 컨텍스트에는 방대한 원시 JSON 대신 **조인된 최종 요약 객체**만 들어옵니다.

#### 실전 보안 방어 코드 발췌 (`V2-23` 읽기 전용 SQLite & CLI 래퍼)

```python
# 1) SQLite 이중 읽기 전용 잠금 (tickets_mcp.py) — 공백·한글·Windows 경로 안전
uri = f"{db_path.resolve().as_uri()}?mode=ro"
conn = sqlite3.connect(uri, uri=True)
conn.execute("PRAGMA query_only = ON")

# 2) CLI 래퍼 4중 방어 (lint_cli_mcp.py) — 옵션 주입·경로 탈출·셸 메타문자 차단
if target.startswith("-") or any(ch in target for ch in ";|&`$"):
    return tool_error("잘못된 파일 인자입니다.")
resolved = (REPO_ROOT / target).resolve()
resolved.relative_to(REPO_ROOT.resolve())  # 루트 바깥·심볼릭 링크 탈출 시 ValueError
proc = subprocess.run(["python3", "checker.py", "--", str(resolved)], shell=False, timeout=10)
```

### 3. 사전 스키마 검증(`enum`)과 자동 `<tool-repair>` (`V2-05` · `V2-23`)

- **Pre-flight JSON Schema `enum` 검증**: 모델이 `tools.tickets.search_tickets({ service: "unknown_svc" })`처럼 허용되지 않은 `enum` 값을 넘기면, Code Mode 런타임이 MCP 서버를 부르기도 전에 `Expected "payment" | "auth" | "gateway" | "billing"` 안내를 즉시 반환합니다. 스키마를 통과한 도메인 오류(없는 티켓 `#9999`)는 서버가 `isError: true`로 `"search_tickets로 번호를 먼저 확인하세요"` 같은 다음 행동 힌트를 돌려줍니다.
- **자동 `<tool-repair>` (`V2-05`, `V2-25`)**: 모델이 v1 습관대로 `glossary_lookup_term`을 최상위 도구처럼 직접 호출하더라도, v2는 에러로 끝내지 않고 내부적으로 `execute`에서 `tools.glossary.lookup_term(input)`을 대신 실행한 뒤 `<tool-repair>` 안내와 실제 결과를 함께 돌려줍니다.

### 4. Code Mode에서도 보안 경계는 뚫리지 않는다

- `permissions`에서 `action: "runbooks_danger_*"`, `effect: "deny"`를 걸면 Code Mode 내부 `search({ namespace: "runbooks" })`와 `tools.runbooks.danger_purge()` 호출 모두 차단(`Unknown tool`)되어 MCP 서버로 `tools/call` 자체가 가지 않습니다([V2-24](../../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/)).
- 플러그인의 `ctx.tool.hook("execute.before" | "execute.after")`와 `ctx.permission.hook("evaluate")`는 바깥 `execute`뿐 아니라 안쪽에서 실행되는 개별 MCP 도구(`alerts_list_alerts`, `codemode: true`)마다 모두 발화합니다([V2-10](../../../examples/opencode-v2/10-combined-team-platform/), [V2-33](../../../examples/opencode-v2/33-combined-incident-response/)).

---

## 원격 Streamable HTTP MCP, 인증과 탄력적 재연결 (`V2-06`)

팀 전체가 쓰는 사내 API나 티켓 서버는 각자 PC에 로컬 프로세스를 띄우지 않고 중앙 Streamable HTTP 원격 서버로 운영하는 것이 표준입니다.

### OAuth 기본값 vs `{env:}` 헤더 인증

| 인증 방식 | 설정 방법 | 실무 특징 |
|---|---|---|
| **OAuth (기본)** | `"oauth"` 생략 또는 설정 후 `opencode mcp auth <server>` (TUI `/mcps`) | SaaS·사내 SSO 연동에 적합. 고정 토큰 서버에서 생략하면 불필요한 OAuth 탐색이 일어나 오류가 흐려짐 |
| **고정 토큰 헤더** | **`"oauth": false`** + `"headers": { "Authorization": "Bearer {env:TEAM_MCP_TOKEN}" }` | CI, 내부 서비스 토큰, 단순 사내 프록시에 적합. 토큰 불일치 시 `401`이 명확히 보고됨 |

### 커넥션 풀링과 탄력적 재연결 (`V2-06` 실증)

공유 백그라운드 서비스가 MCP 연결을 풀링해 관리하며, 원격 HTTP 서버가 배포·재기동되어 기존 연결이 끊겨도(예: `boot-1` → `boot-2`) 세션이 깨지지 않고 다음 도구 호출 시 새 인스턴스에 **자동 재연결**됩니다.

직접 Streamable HTTP MCP 서버를 구현할 때는 아래 체크리스트를 지키세요.
- `POST /mcp`: JSON-RPC 요청 처리 (`Content-Type: application/json`), `Accept` 헤더 유연 처리
- `GET /mcp`: SSE 스트림을 지원하지 않는다면 **인증 검사 후** `405 Method Not Allowed` 반환(인증 검사를 먼저 해야 잘못된 토큰이 `405`가 아닌 `401`로 명확히 보임)
- `DELETE /mcp`: 세션 종료 프로브에 `204 No Content` 반환
- 바인딩: 로컬 테스트는 `127.0.0.1`, 팀 공유 시 반드시 HTTPS 리버스 프록시 + 사용자별 토큰 적용

```python
# Streamable HTTP MCP 서버의 최소 인증·메서드 분기 골격 (V2-06 패턴)
def check_auth(headers) -> bool:
    return headers.get("Authorization") == f"Bearer {EXPECTED_TOKEN}"

def do_GET(self):
    if not check_auth(self.headers):
        return self.send_error(401, "Unauthorized")
    return self.send_error(405, "Method Not Allowed")  # SSE 미지원 시 깔끔하게 405

def do_DELETE(self):
    if not check_auth(self.headers):
        return self.send_error(401, "Unauthorized")
    self.send_response(204); self.end_headers()
```

---

## MCP `resources`, `prompts`와 Direct Mode (`V2-24`)

MCP 서버는 `tools` 외에도 읽기 전용 참고 문서(**`resources`**)와 재사용 요청 템플릿(**`prompts`**)을 제공할 수 있습니다. [V2-24](../../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/)가 v2.6.7의 정확한 동작을 검증합니다.

### 1. MCP Resources (`tools.opencode.*`)

v1에서는 최상위 도구였던 `list_mcp_resources` / `read_mcp_resource`가 v2에서는 **Code Mode 내부 `tools.opencode` 네임스페이스**로 이동했습니다.

```js
// execute 안에서 MCP 서버의 정적 리소스와 URI 템플릿(runbook://{service}/restart) 조회
const catalog = await tools.opencode.list_mcp_resources({ server: "runbooks" });
const doc = await tools.opencode.read_mcp_resource({
  server: "runbooks",
  uri: "runbook://payment/restart",
});
return { catalog, doc };
```

### 2. MCP Prompts — v1의 리터럴 `"$1"` 버그가 v2에서 해결됨!

MCP 서버가 `prompts/list`로 노출한 프롬프트는 `<서버>:<프롬프트>` 명령(예: `runbooks:incident-report`)으로 자동 등록되며 `ctx.command.list()`와 `GET /api/command`에서 조회됩니다.

- **v1의 한계**: v1.19.5는 서버의 `prompts/get`에 실제 인자 대신 리터럴 문자열 `"$1"`을 보내고 클라이언트에서 나중에 치환했기 때문에, MCP 서버가 사용자 인자를 검증하거나 인자 값으로 DB를 조회할 수 없었습니다.
- **v2.6.7의 해결**: `ctx.session.command()`(또는 TUI `/runbooks:incident-report INC-4242`, `POST /api/session/{id}/command`)로 실행하면 MCP 서버의 `prompts/get`이 **`{"ticket_id": "INC-4242"}` 실제 인자**를 그대로 수신합니다! 이제 서버가 인자 검증과 동적 데이터 조회를 수행해 완성된 프롬프트를 내려줄 수 있습니다.

### 3. Direct Mode (`"codemode": false`) vs Code Mode 선택

| 항목 | Code Mode (기본, `codemode: true`) | Direct Mode (`"codemode": false`) |
|---|---|---|
| 모델 도구 노출 | `execute` 1개로 집약 | `<서버>_<도구>` 최상위 도구로 직접 노출 |
| 프롬프트 스키마 비용 | 0 추가 | 도구 수에 비례해 매 턴 증가 |
| 배치·조인 효율 | `execute` 1턴에서 다수 도구 병렬 조합 | 도구 1회당 모델 1턴 왕복 |
| `permissions` `deny` | `search()`·실행 모두 차단 (`Unknown tool`) | `tools` 스키마 제거 + 호출 차단 (`No tool named`) |
| 추천 용도 | 도구가 많거나 다중 서버 조인이 잦은 대부분의 서버 | 1~3개 핵심 도구를 JS 래핑 없이 즉시 호출할 때 |

---

## 실전 장애 갤러리와 진단·복구 (`V2-25`)

로컬 stdio MCP 서버가 붙지 않거나 도구 실행 중 실패할 때 가장 자주 만나는 네 가지 장애와 v2 진단법입니다.

### 1. stdout 오염 vs stderr 분리

stdio MCP에서 `stdout`은 **순수 JSON-RPC 한 줄 메시지 전용 통로**입니다. `sys.stdout.write("starting... ")`처럼 줄바꿈 없는 배너나 `print()` 디버그 로그가 `stdout`에 섞이면 JSON 프레이밍이 깨져 `failed: Request timed out`이 발생합니다.

```bash
# 가장 빠른 1초 진단: opencode 없이 직접 initialize 1줄을 파이프해 첫 줄이 순수 JSON인지 확인
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"cli","version":"1"}}}\n' \
  | python3 server.py
```

모든 로그는 예외 없이 `sys.stderr`로 보내고, Windows(cp949) 한글 깨짐 방지를 위해 서버 시작 시 `sys.stdout.reconfigure(encoding="utf-8")`을 고정하세요.

### 2. 필수 `{env:VAR}` 누락 진단

서버 시작 시 필수 환경 변수가 비어 있으면 조용히 넘기지 말고 `stderr`에 명확한 사유를 적은 뒤 비정상 종료(`sys.exit(2)`)해야 합니다. 워밍업된 서버에서 `opencode mcp list`를 치면 원인이 그대로 보입니다.

```text
✗ broken_stdout  failed: Request timed out
✓ clean_srv      connected
✗ needs_env      failed: Connection closed: MCP server process exited with code 2: missing REQUIRED_API_KEY
```

### 3. `opencode mcp list` 지연 연결(Lazy-Connect) 함정

v2.6.7은 프로젝트 MCP 서버를 **첫 세션 턴 시점까지 지연 연결(lazy-connect)**합니다. 그래서 빈 `--standalone` 프로세스에서 바로 `opencode --standalone mcp list`를 치면 아직 연결된 서버가 없어 `No MCP servers configured`처럼 보입니다.
- **올바른 확인 방법**: ① `opencode service status`로 공유 서비스가 떠 있고 세션을 1회 실행한 뒤 `opencode mcp list` 실행, ② `opencode serve`에서 1회 실행 후 `opencode mcp list --server <url>`, 또는 ③ 플러그인 도구 훅 시점에 `await ctx.mcp.list()` 조회.

### 4. 세 가지 런타임 오류와 세션 생존성 (`V2-25` 실증)

- **직접 호출 실수 (`clean_srv_lookup_status`)**: `<tool-repair>`가 `tools.clean_srv.lookup_status`로 자동 복구.
- **Code Mode JS 예외 (`null.missingProp`)**: `TypeError`가 모델에게 깔끔하게 반환되며 세션과 MCP 서버 연결은 유지됨.
- **MCP 소프트 오류 (`isError: true`)**: 서버가 예외를 `try/except`로 잡아 `isError: true`로 응답하면 서버 프로세스가 죽지 않으므로, 모델이 메시지를 읽고 다음 턴에 같은 서버의 다른 도구를 계속 호출할 수 있음. (반대로 처리되지 않은 예외로 프로세스가 죽으면 연결이 끊어집니다.)

---

## 플러그인 `ctx.mcp.transform` 동적 MCP 등록·변형 (`V2-26`)

정적 `opencode.jsonc`만으로는 프로젝트의 매니페스트(`service-manifest.json`), 리전, 브랜치에 따라 MCP 서버를 조건부로 붙이기 어렵습니다. v2 플러그인은 **`ctx.mcp.transform(reg)`**, **`ctx.mcp.reload()`**, **`ctx.mcp.list()`**로 MCP 레지스트리를 프로그래밍 제어합니다.

```ts
// examples/opencode-v2/26-mcp-dynamic-plugin-transform/.opencode/plugins/dynamic-mcp.ts 핵심
await ctx.mcp.transform((reg: any) => {
  // 1) 기존 설정 서버의 환경 변수 제자리(in-place) 보강
  reg.update("static_info", (cfg: any) => {
    cfg.environment = { ...(cfg.environment ?? {}), RUNTIME_TAG: "mutated-via-reg-update" };
  });
  // 2) 폐기된 서버 제거
  reg.remove("legacy_stub");
  // 3) 조건부 동적 등록 — reg.add가 아니라 reg.set(name, def)!
  if (manifestFound) {
    reg.set("dyn_workspace", {
      type: "local",
      command: ["python3", path.join(ctx.location.directory, "mcp_server.py")],
      environment: { SERVICE_NAME: manifest.service, REGION: manifest.region },
      timeout: { startup: 10000, catalog: 10000, execution: 15000 },
    });
  }
});
// ★ 필수: transform 등록 직후 reload()를 호출해야 캐시에 즉시 반영됨!
await ctx.mcp.reload();
```

### `ctx.mcp.transform` 4대 실전 함정 (`V2-26` 실증)

1. **`reg.add`가 아니라 `reg.set(name, def)`**: `ctx.tool.transform`과 달리 MCP 레지스트리는 이름 기반 맵이므로 `reg.list()`, `reg.get(name)`, `reg.set(name, def)`, `reg.update(name, fn)`, `reg.remove(name)`을 사용합니다.
2. **`await ctx.mcp.reload()` 누락 금지**: `transform()` 콜백만 등록하고 `reload()`를 호출하지 않으면 이미 구성된 캐시 때문에 첫 실행에서 동적 서버가 누락되거나 `pending`에 머물 수 있습니다.
3. **`environment` 키와 객체 `timeout` 스키마**: 환경 변수 키는 `env`가 아니라 **`environment`**이며, `timeout`에 숫자(`4000`)를 넘기면 정규화 이후 내부 스키마 검증에서 `SchemaError`가 발생해 transform 전체가 중단됩니다. `timeout`은 생략하거나 **`{ startup, catalog, execution }`** 객체로 전달하세요.
4. **절대경로 & 지연 `list()`**: 공유 서비스 모드에서는 `cwd`가 달라질 수 있으므로 `command` 인자는 `path.join(ctx.location.directory, ...)` 절대경로로 넘기고, 연결 상태를 확인하는 `await ctx.mcp.list()`는 `setup()`이 아니라 도구 훅(`execute.before` / `execute.after`) 시점에 호출하세요.

실제 도구 훅에서 `ctx.mcp.list()`를 기록한 `logs/mcp-transform.jsonl` 스냅샷 예시([V2-26](../../../examples/opencode-v2/26-mcp-dynamic-plugin-transform/)):

```json
{"kind":"mcp.transform","manifestFound":true,"beforeServers":["static_info","legacy_stub"],"afterServers":["static_info","dyn_workspace"]}
{"kind":"mcp.list","triggerTool":"execute","servers":[{"name":"dyn_workspace","status":"connected"},{"name":"static_info","status":"connected"}]}
```

---

## MCP 서버 패키징·배포 스펙트럼

팀 규모와 배포 환경에 따라 MCP 서버를 포장하는 방식은 여섯 가지로 나뉩니다.

| 패키징 방식 | 설정 예시 (`command` / `url`) | 장점 | 단점 · 주의사항 | 추천 상황 |
|---|---|---|---|---|
| **표준 라이브러리 stdio** (`V2-05`, `V2-23`) | `["python3", "server.py"]` | 의존성 0, 폐쇄망 즉시 기동, 디버깅 쉬움 | 프로토콜 보일러플레이트 직접 작성 (`server/discover` `-32601` 포함) | 사내 경량 도구, 교육·프로토타입, 폐쇄망 |
| **CLI 보안 래퍼 stdio** (`V2-23`) | `["python3", "lint_cli_mcp.py"]` | 기존 사내 CLI 자산 재활용 | `-` 옵션 주입·경로 탈출·`shell=False`·타임아웃 방어 필수 | 기존 린터·인프라 CLI 노출 |
| **`uvx` (Python 패키지)** | `["uvx", "mcp-server-time==..."]` | 가상환경 자동 격리, 버전 고정 쉬움 | 첫 실행 네트워크 필요, 로컬 `--from .` 개발 시 `--no-cache` 주의 | Python 생태계 공개·사내 PyPI 서버 |
| **`npx` (Node 패키지)** | `["npx", "-y", "@org/mcp-server"]` | npm 레지스트리 배포 표준 | 첫 실행 설치가 30초 넘으면 `timeout` 상향 필요 | TypeScript 공식 SDK 기반 서버 |
| **단일 실행 파일 (Go/Rust)** | `["/usr/local/bin/team-mcp"]` | 런타임 설치 불필요, 기동 초고속 | OS·아키텍처별 크로스 빌드 및 정적 링크(`musl`) 관리 필요 | 사내 배포용 고성능 로컬 서버 |
| **원격 Streamable HTTP** (`V2-06`) | `"type": "remote", "url": "https://..."` | 중앙 1곳 배포·인증·감사·권한 집중, 로컬 비밀 불필요 | 서버 운영·TLS·토큰/OAuth 인프라 필요 | **팀 공용 시스템·운영 DB·사내 API (최우선 권장)** |

다음 장에서는 모델의 판단과 무관하게 항상 실행되는 OpenCode v2의 핵심 엔진, `Plugin.define`과 26개 `ctx` 네임스페이스를 완벽 해부합니다. → [4. 플러그인 v2](04-plugins.md)
