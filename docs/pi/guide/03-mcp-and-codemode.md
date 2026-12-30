# 3. MCP 4종 노출 전략과 QuickJS `codemode` 샌드박스 심층

이 문서는 **pi 1.11.0**의 `mcp.json` 설정 구조, stdio와 Streamable HTTP 전송 및 CLI 수명주기(`pi mcp add/list/remove/login/logout`), **4종 `exposure` 전략(`codemode`·`deferred`·`direct`·`hidden`)**, **QuickJS `codemode` 샌드박스**의 런타임 탐색·트랜잭션 상태(`store`/`load`)·`// @options`·`models.classify`, 실측 컨텍스트 절감 수치(**16개 도구 52.5% 절감**, **3방식 정량 비교**), MCP 리소스, Extension 동적 MCP 핫스왑, 그리고 장애 격리·복구까지 전 과정을 다룹니다.
모든 수치와 동작은 실제 **pi 1.11.0** 바이너리에서 직접 계측·검증했습니다.

관련 예제: [PI-05 4종 Exposure](../../../examples/pi/05-mcp-exposure-modes/) · [PI-06 Codemode 필터링·상태](../../../examples/pi/06-codemode-sandbox/) · [PI-13 동적 MCP·`parentToolCallId`](../../../examples/pi/13-extension-dynamic-mcp/) · [PI-20 Streamable HTTP·CLI 수명주기](../../../examples/pi/20-mcp-http-and-cli-lifecycle/) · [PI-21 SQLite+CLI 듀얼 MCP 조인](../../../examples/pi/21-mcp-sqlite-and-cli-wrapper-codemode/) · [PI-22 Codemode 심층·52.5% 절감](../../../examples/pi/22-codemode-discovery-and-limits/) · [PI-23 MCP 장애 격리·복구](../../../examples/pi/23-mcp-pitfalls-and-recovery/) · [PI-24 런타임 MCP 핫스왑](../../../examples/pi/24-extension-dynamic-tools-and-mcp/) · [PI-33 3방식 비교](../../../examples/pi/33-combined-three-ways-comparison/)

---

## `mcp.json` 스키마와 설정 위치

Pi는 전역(`~/.pi/agent/mcp.json`)과 프로젝트(`.pi/mcp.json`, Project Trust 승인 필요) 두 위치에서 MCP 서버를 로드합니다. 최상위 키는 **`"mcpServers"`**입니다.

```json
{
  "mcpServers": {
    "tickets": {
      "command": "python3",
      "args": ["tickets_mcp.py"],
      "env": {
        "TICKETS_DB": "${TICKETS_DB}"
      },
      "exposure": "codemode",
      "description": "읽기 전용 장애 티켓 SQLite 조회 서버"
    },
    "catalog": {
      "command": "python3",
      "args": ["catalog_mcp.py"],
      "exposure": "codemode",
      "toolExposure": {
        "get_service": "direct",
        "search_*": "deferred",
        "delete_*": "hidden"
      }
    },
    "ops_http": {
      "url": "https://mcp.internal.example/mcp",
      "headers": {
        "Authorization": "Bearer ${OPS_MCP_TOKEN}"
      },
      "exposure": "codemode",
      "description": "원격 Streamable HTTP 운영 메트릭 및 런북 서버"
    }
  }
}
```

### 환경 변수·명령 치환과 OpenCode v2 대비 차이

- **`env` / `headers` 값 치환**: `${ENV_VAR}` 환경 변수 참조와 `!command` 셸 실행 출력 주입을 지원합니다.
- **서버 비활성화 및 필터링**: 도구별 세밀 제어는 `toolExposure` 글롭 패턴으로 수행하고, 레거시 `"type": "sse"` 항목은 `pi 1.11.0`에서 지원하지 않고 `errors` 배열에 거부 보고됩니다([PI-23](../../../examples/pi/23-mcp-pitfalls-and-recovery/)).

---

## stdio vs Streamable HTTP 및 CLI 수명주기 (`PI-20`)

로컬 CLI·SQLite처럼 개발자 머신 안에서 도는 도구는 **stdio**로, 팀이 공유하는 사내 API·모니터링·티켓 시스템은 **Streamable HTTP**로 연결합니다.

### `pi mcp` CLI 관리 명령

```bash
# 1) 프로젝트 로컬(.pi/mcp.json)에 Streamable HTTP 서버 추가 (평문 토큰 대신 환경 변수 참조!)
pi mcp add ops -l \
  --url http://127.0.0.1:8765/mcp \
  --bearer-token-env-var OPS_MCP_TOKEN \
  --exposure codemode \
  --description "Ops telemetry and runbooks"

# 2) 연결 상태·도구 수·리소스 지원 여부 JSON 점검 (1개라도 실패 시 exit 1!)
OPS_MCP_TOKEN=demo-secret pi mcp list --json

# 3) OAuth 지원 원격 서버 로그인 / 로그아웃
pi mcp login <server-name>
pi mcp logout <server-name>

# 4) 로컬 설정에서 서버 제거
pi mcp remove ops -l
```

### Streamable HTTP 실무 4대 핵심 규칙 (`PI-20` 실증)

1. **토큰 하드코딩 금지 (`--bearer-token-env-var`)**: `--header "Authorization=Bearer raw-secret"` 대신 `--bearer-token-env-var OPS_MCP_TOKEN`을 쓰면 `.pi/mcp.json`에 `"Authorization": "Bearer ${OPS_MCP_TOKEN}"`만 저장되어 Git 유출을 막습니다. 환경 변수가 비어 있거나 토큰이 틀려 HTTP `401`이 오면 `pi mcp list --json`이 즉시 `state: "failed"`와 **`exit 1`**을 반환해 CI에서 fail-fast로 잡힙니다.
2. **`pi mcp list`는 `trust.json`을 직접 검사한다**: 세션 실행(`pi -p`)은 `--approve`나 전역 `defaultProjectTrust: "always"`로 프로젝트 리소스를 승인할 수 있지만, 세션 밖에서 실행하는 `pi mcp list` CLI는 `~/.pi/agent/trust.json`에 저장된 신뢰 경로만 인정합니다. 미신뢰 상태에서는 `.pi/mcp.json`을 무시하고 `"note": ".../.pi/mcp.json is ignored because the project is not trusted."`를 출력합니다.
3. **HTTP `404` 세션 만료 자동 재초기화 vs 하드 TCP 리셋 비자동 재시도**:
   - Streamable HTTP 서버가 롤링 재기동(`boot_id: 1 → 2`)되어 기존 `Mcp-Session-Id`가 무효화되었을 때 서버가 표준대로 **HTTP `404`**를 반환하면, `pi 1.11.0`은 클라이언트 세션을 깨지 않고 투명하게 새 `initialize`를 수행한 뒤 호출을 재실행합니다([PI-20](../../../examples/pi/20-mcp-http-and-cli-lifecycle/)).
   - 반대로 소켓이 요청 도중 강제로 끊기는 **하드 TCP 리셋(ECONNRESET / connection refused)**은 프로토콜 만료가 아닌 전송 계층 오류로 보고되어 단일 호출 내에서 무작정 자동 재시도되지 않습니다(소켓 재바인딩 이후 새 요청·연결 시에는 동일 URL로 정상 복구됨). 따라서 세션형 HTTP MCP 서버는 재기동 시 알 수 없는 `Mcp-Session-Id`에 반드시 HTTP `404`를 반환하도록 구현하세요.
4. **MCP 리소스 도구 자동 등록**: 연결된 서버가 `capabilities.resources`를 광고하면 `list_mcp_resources`, `list_mcp_resource_templates`, `read_mcp_resource` 도구가 자동 활성화되어 런북 마크다운(`ops://runbooks/...`)이나 SLO 설정 JSON(`ops://config/slo.json`)을 모델 또는 `codemode` 안에서 직접 읽을 수 있습니다.

### Streamable HTTP MCP 서버 구현 필수 체크리스트 (`PI-20`)

사내 HTTP MCP 서버를 직접 구현하거나 프록시할 때는 아래 5가지 프로토콜 규약을 지키면 `pi 1.11.0`의 연결·인증·재시작 복구가 매끄럽게 동작합니다.

| 엔드포인트 / 헤더 | 필수 동작 | 어겼을 때 발생하는 문제 |
|---|---|---|
| `Authorization: Bearer ...` 검사 | `POST`/`GET`/`DELETE` **모든 메서드에서 라우팅보다 먼저** 검사해 불일치 시 `401 Unauthorized` 반환 | 잘못된 토큰인데 `405`나 모호한 오류가 돌아와 인증 원인 추적 불가 |
| `POST /mcp` (`initialize`) | 새 `Mcp-Session-Id` 응답 헤더 발급 및 `protocolVersion`·`capabilities` 반환 | 세션 추적 불가 |
| `POST /mcp` (후속 요청) | 서버 재기동 등으로 알 수 없는 `Mcp-Session-Id` 수신 시 **반드시 HTTP `404` 반환** | `500`이나 `400`을 반환하면 `pi`가 만료 세션 재초기화 경로를 타지 못함 |
| `DELETE /mcp` | 세션 종료 정리 후 `204 No Content` 반환 | 클라이언트 종료 시 경고 발생 |
| `capabilities.resources` | 런북·설정 등 정적/템플릿 읽기 전용 문서를 `resources/list` + `resources/read`로 노출 | `list_mcp_resources` / `read_mcp_resource` 자동 활성화 누락 |

---

## 4종 `exposure` 전략 완전 의사결정표 (`PI-05` · `PI-23`)

Pi의 가장 큰 차별점 중 하나는 MCP 도구를 **서버 단위(`exposure`)**와 **도구 글롭 패턴 단위(`toolExposure`)**로 4단계 노출 제어할 수 있다는 점입니다.

| `exposure` 모드 | 초기 LLM `tools` 선언 | QuickJS `codemode` 호출 | `tool_search` 동적 적재 | 적합한 도구 및 사용 시나리오 |
|---|---|---|---|---|
| **`codemode`** *(기본값)* | 아니오 (0 B 추가) | **예 (`tools.mcp__<srv>__<tool>`)** | 예 | 대부분의 서버: 대량 결과 필터링, `Promise.all` 배치·교차 조인, 다수 도구 보유 서버 |
| **`deferred`** | 아니오 (0 B 추가) | 예 | **예** (다음 턴 `tools`에 추가) | 도구가 수십 개인 대형 서버에서 필요할 때만 최상위 도구 스키마를 꺼내 쓰고 싶을 때 |
| **`direct`** | **예 (`mcp__<srv>__<tool>`)** | 예 | 불필요 (이미 선언됨) | 매 턴 자주 호출하는 핵심 도구 1~3개 (JS 래핑 없이 직접 호출) |
| **`hidden`** | **아니오** | **아니오 (원천 거부)** | **아니오 (검색 제외)** | `delete_*`, `danger_*`, `drop_*` 등 **프롬프트 지시가 아닌 런타임 수준에서 완전 봉인할 위험 도구** |

> **보안 원칙 (`PI-23`)**: "삭제 도구를 부르지 마라"고 시스템 프롬프트에 적는 대신 `toolExposure: { "danger_*": "hidden", "delete_*": "hidden" }`을 설정하면 LLM 스키마, `searchTools()`, `tool_search`, QuickJS `codemode` 호출 경로 4곳 전체에서 원천 차단됩니다.

### 실무 혼합 `mcp.json` 예시 (`PI-05` · `PI-22` 패턴)

하나의 서버 안에서도 도구 성격에 따라 4가지 모드를 조합하는 것이 가장 효율적입니다.

```json
{
  "mcpServers": {
    "enterprise": {
      "command": "python3",
      "args": ["enterprise_mcp.py"],
      "exposure": "codemode",
      "toolExposure": {
        "ping": "direct",
        "deploy_*": "deferred",
        "danger_*": "hidden"
      },
      "description": "4도메인(billing/deploy/incident/audit) 16도구 엔터프라이즈 서버"
    }
  }
}
```

- `ping`: 매 턴 1초 헬스체크 용도 → `direct` (최상위 선언)
- `deploy_*`: 배포 작업 시에만 `tool_search`로 동적 로드 → `deferred`
- `billing_*`, `incident_*`, `audit_*`: 대량 조회·집계 → 기본값 `codemode` (초기 스키마 0 B)
- `danger_*`: 파괴적 초기화 도구 → `hidden` (모든 경로에서 봉인)

---

## QuickJS `codemode` 샌드박스 심층 해부 (`PI-06` · `PI-21` · `PI-22`)

기존 MCP 클라이언트는 도구 20~100개의 JSON 스키마를 매 턴 프롬프트에 쏟아 붓고, 대용량 조회 결과를 그대로 LLM 컨텍스트에 넣어 토큰과 추론 정확도를 모두 낭비했습니다. Pi는 내장 **QuickJS JavaScript 샌드박스(`codemode` 도구, 파라미터 이름 `code`)** 안에서 모델이 직접 JS를 실행해 여러 MCP 도구를 호출·필터링·집계하고 **최종 요약 JSON만** 반환하게 합니다.

### 1. 실측 컨텍스트 스키마 절감 수치 (`PI-22` · `PI-33`)

#### (A) 16개 엔터프라이즈 MCP 도구 서버 정량 계측 ([PI-22](../../../examples/pi/22-codemode-discovery-and-limits/))

4개 도메인(`billing`, `deploy`, `incident`, `audit`) × 4도구 = 16개 도구를 가진 `enterprise_mcp.py`에서 실제 `pi 1.11.0`이 LLM에 전송한 HTTP 요청 본문의 `tools` 배열 크기를 바이트 단위로 계측한 결과입니다.

| 노출 설정 | LLM `tools` 개수 | 개별 MCP 스키마 수 | `tools` JSON 크기 | 절감 효과 |
|---|---:|---:|---:|---:|
| `exposure: "direct"` | 20개 (내장 4 + MCP 16) | 16개 | **11,437 B** | 기준 |
| `exposure: "codemode"` (`deploy_*`=`deferred`) | 6개 (내장 4 + `codemode` + `tool_search`) | **0개** | **5,437 B** | **-6,000 B (-52.5%)** |

도구가 16개일 때 이미 절반 이상(52.5%)을 절감하며, MCP 서버·도구가 50개·100개로 늘어나도 `codemode`의 `tools` 크기는 **약 5.4 KB 상수(`O(1)`)**로 고정되는 반면 `direct`는 선형(`O(N)`)으로 팽창합니다.

#### (B) 동일 릴리스 감사 업무 3방식 스키마·턴 비교 ([PI-33](../../../examples/pi/33-combined-three-ways-comparison/))

| 방식 | `req.tools` 개수 | `tools` JSON 크기 | 2개 릴리스 감사 LLM 턴 |
|---|---:|---:|---:|
| Way 1: Skill (`scripts/release_audit.py`) | 4개 | **2,956 B** (+0 B) | 3턴 (`bash` × 2 + 응답) |
| Way 2: TS Extension (`release_audit`) | 5개 | **3,369 B** (+413 B) | 3턴 (`release_audit` × 2 + 응답) |
| Way 3: Codemode MCP (6개 도구) | 5개 | **4,767 B** (+1,811 B 고정) | **2턴** (`Promise.all` 1턴 + 응답) |

### 2. 단일 턴 다중 MCP 병렬 교차 조인 (`PI-21`)

[PI-21](../../../examples/pi/21-mcp-sqlite-and-cli-wrapper-codemode/)은 두 개의 보안 강화 stdio MCP 서버를 하나의 `codemode` 턴에서 병렬 조인합니다.

- **`tickets` (`tickets_mcp.py`)**: SQLite DB를 `?mode=ro` URI + `PRAGMA query_only = ON` 이중 읽기 전용 잠금, `?` 파라미터 바인딩, `group_by` 화이트리스트, 상한(`MAX_LIMIT=20`)으로 보호.
- **`lintcli` (`lint_cli_mcp.py`)**: 정적 분석 CLI(`checker.py`)를 `shell=False`, `-` 옵션 주입 차단 + `--` 구분자, 셸 메타문자(`; | & \` $`) 거부, `Path.resolve().relative_to(REPO_ROOT)` 경로 탈출 차단, 10초 타임아웃, 40줄 출력 상한으로 보호.

```js
// 모델이 codemode({ code })로 실행하는 단일 턴 2단계 Promise.all 교차 조인 (PI-21 실증)
const [openRes, statsRes, filesRes] = await Promise.all([
  tools.mcp__tickets__search_tickets({ status: "open", limit: 10 }),
  tools.mcp__tickets__ticket_stats({ group_by: "severity" }),
  tools.mcp__lintcli__list_files({}),
]);
const tickets = JSON.parse(openRes.content[0].text).tickets;
const scans = await Promise.all(
  tickets.map(async (t) => {
    const res = await tools.mcp__lintcli__scan_file({ file: t.file_hint });
    return { ticket: t.id, service: t.service, severity: t.severity, lint: JSON.parse(res.content[0].text) };
  }),
);
return { stats: JSON.parse(statsRes.content[0].text), totalFiles: JSON.parse(filesRes.content[0].text).files.length, correlated: scans };
```

4~5턴의 왕복과 원시 JSON 누적을 **단 1턴의 `codemode` 실행**으로 압축하고, LLM에는 조인된 최종 요약 객체만 전달합니다.

#### 듀얼 MCP 서버 보안 경계 핵심 코드 발췌 (`PI-21`)

```python
# 1) SQLite 이중 읽기 전용 잠금 (tickets_mcp.py) — URI + PRAGMA + 화이트리스트 + 상한
uri = f"{db_path.resolve().as_uri()}?mode=ro"
conn = sqlite3.connect(uri, uri=True)
conn.execute("PRAGMA query_only = ON")
ALLOWED_GROUP_BY = {"status", "severity", "service"}
limit = max(1, min(int(args.get("limit", 10)), 20))  # MAX_LIMIT=20 강제

# 2) CLI 래퍼 4중 보안 방어 (lint_cli_mcp.py) — 옵션 주입·메타문자·경로 탈출·타임아웃
if target.startswith("-") or any(ch in target for ch in ";|&`$"):
    return tool_error("잘못된 파일 인자입니다.")
resolved = (REPO_ROOT / target).resolve()
resolved.relative_to(REPO_ROOT.resolve())  # REPO_ROOT 바깥·심볼릭 링크 탈출 시 ValueError!
proc = subprocess.run(["python3", "checker.py", "--", str(resolved)], shell=False, timeout=10)
```

### 3. 런타임 탐색 API, 트랜잭션 `store()`/`load()`, `// @options`, `models.classify` (`PI-06` · `PI-22`)

QuickJS `codemode` 샌드박스 내부에서 사용할 수 있는 전역 API와 제약 사항 전체 레퍼런스입니다.

| 전역 / 지시어 | 동작 및 실전 주의점 (`pi 1.11.0` 실증) |
|---|---|
| `tools.mcp__<srv>__<tool>(args)` | MCP 도구 호출. 반환값은 `CallToolResult` (`{ content, structuredContent?, isError? }`). `isError: true`는 예외를 던지지 않고 정상 resolve되므로 `if (res.isError)`로 분기 가능. 반면 스키마 위반(enum 오류 등)은 `Error`로 reject되어 `try/catch` 포착 가능 |
| `await api(namespace \| tool \| { query, namespace?, limit? })` | 네임스페이스·도구 시그니처를 압축 TypeScript 선언으로 조회. **백그라운드 연결 중인 MCP 서버(pending namespace)를 자동 대기!** |
| `await searchTools(query, { limit?, namespace? })` | BM25 관련도 순으로 호출 가능한 도구 검색 (`{ name, description }[]`) |
| `await describeTool(name)` / `await describeNamespace(name)` | 개별 도구 상세 스키마 또는 서버 `instructions`·도구 목록 조회 (`describeNamespace`도 pending 대기) |
| `ALL_TOOLS` | 워커 시작 시점의 호출 가능 도구 정적 스냅샷 배열. **첫 턴 주의**: `direct` 도구가 없는 `codemode`/`deferred` 서버는 백그라운드 비동기 연결되므로 첫 턴 `ALL_TOOLS`에는 아직 미연결 서버가 비어 있을 수 있음 → 첫 턴에는 반드시 `await api("<server>")` 사용! |
| `store(key, value)` / `load(key)` | 다중 `codemode` 턴 간 JSON 상태 영속화(`codemode-store` 세션 엔트리; 키당 256 KB, 전체 1 MB). `store(key, undefined)`로 키 삭제. **트랜잭션 롤백**: 스크립트가 예외로 실패하면 해당 턴의 `store()` 쓰기는 자동 폐기되어 기존 상태 오염 방지([PI-22](../../../examples/pi/22-codemode-discovery-and-limits/)) |
| `// @options: {"max_output_tokens": 500, "timeout_ms": 15000}` | 출력 토큰 상한 및 실행 타임아웃 지정. **반드시 주석·빈 줄 없이 스크립트 1번 줄에 위치해야 함** (2번 줄 이후 배치 시 실행 전 즉시 오류 거부!) |
| `models.classify(...)` | `models.json`에 `type: "classifier"`로 선언된 경량 판별기 모델을 QuickJS 스크립트 안에서 직접 호출해 대량 항목을 저비용 필터링·분류 |
| **샌드박스 보안·자원 제한** | QuickJS VM 메모리 **256 MB** 제한, Node API·파일시스템·네트워크·타이머(`setTimeout`) 없음, 동시 워커 기본 2개(`PI_CODEMODE_MAX_WORKERS`), 중첩 `codemode` 호출 금지 |

> **부분 출력 보존과 비원자적 외부 호출 주의 (`PI-22`)**: `codemode` 스크립트 도중 예외가 발생하면 `store()` 쓰기는 자동 롤백되고 예외 직전까지 `text(...)`로 출력한 내용은 보존되지만, 예외 이전에 이미 호출된 외부 MCP 도구의 side-effect는 되돌려지지 않으며 결과 말미에 `Tool calls made before the failure (they are not undone)` 경고가 붙습니다.

### 4. QuickJS `codemode` 실전 레시피 4선 (`PI-06` · `PI-22`)

```js
// [레시피 1] 50개 서비스 중 critical 5개만 필터링 + 다음 턴으로 ID 배열 영속화 (PI-06)
const res = await tools.mcp__catalog__list_all({});
const items = JSON.parse(res.content[0].text);
const critical = items.filter((x) => x.tier === "critical").map((x) => x.id);
store("critical_ids", critical);
return { total: items.length, criticalCount: critical.length, critical };

// [레시피 2] 후속 턴에서 이전 store() 상태 로드 + 상세 1건 조회 후 키 삭제 (PI-06 & PI-22)
// @options: {"max_output_tokens": 500, "timeout_ms": 15000}
const saved = load("critical_ids");
const first = await tools.mcp__catalog__get_item({ id: saved[0] });
store("critical_ids", undefined); // 완료 후 상태 키 정리!
return { fromStore: saved.length, detail: JSON.parse(first.content[0].text) };

// [레시피 3] 첫 턴 백그라운드 연결 안전 대기 + BM25 도구 탐색 (PI-22)
const tsApi = await api("enterprise"); // ALL_TOOLS 대신 첫 턴은 반드시 await api()!
const hits = await searchTools("billing invoice overdue", { limit: 3 });
const detail = await describeTool(hits[0].name);
return { sigLength: tsApi.length, topHits: hits, hasSchema: Boolean(detail) };

// [레시피 4] isError: true 방어 분기 (QuickJS에서 isError는 예외가 아니라 정상 resolve!)
const r = await tools.mcp__healthy__lookup_record({ id: "REC-999" });
if (r.isError) {
  // 복구 힌트를 보고 같은 스크립트 안에서 바로 재시도 가능!
  const retry = await tools.mcp__healthy__lookup_record({ id: "REC-001" });
  return { recovered: true, record: JSON.parse(retry.content[0].text) };
}
```

### 5. `deferred` 도구와 `tool_search` 동적 적재 (`PI-05` · `PI-22`)

`exposure: "deferred"` 또는 `toolExposure: { "deploy_*": "deferred" }`로 설정된 도구는 초기 `tools` 배열에서 숨겨져 있다가, 모델이 `tool_search({ query: "deploy canary health" })`를 호출하면 **바로 다음 턴의 LLM 요청 `tools` 배열에 해당 MCP 도구의 스키마가 동적으로 추가**됩니다.

---

## Extension 동적 MCP 등록·핫스왑과 `parentToolCallId` (`PI-13` · `PI-24`)

정적 `.pi/mcp.json`만으로는 "조사 단계에서는 읽기 전용 지식 서버만 연결하고, 실행 단계로 전환된 뒤에야 배포 게이트 서버를 연결"하거나 "특정 환경 변수/권한에 따라 조건부 서버 등록"을 구현하기 어렵습니다. Extension은 런타임 API로 MCP 서버를 직접 제어합니다.

```ts
// PI-13 & PI-24 실증: 동적 MCP 등록·핫스왑과 중첩 호출 추적
pi.registerMcpServer("research_kb", {
  command: "python3",
  args: [researchServer],
  exposure: "codemode",
  description: "아키텍처 스펙 조회 전용 서버",
});

// 단계 전환 시 기존 서버 연결을 닫고(즉시 호출 차단) 새 서버를 핫스왑!
await pi.unregisterMcpServer("research_kb");
pi.registerMcpServer("exec_ops", {
  command: "python3",
  args: [deployServer],
  exposure: "codemode",
});
const activeServers = pi.getMcpServers(); // ["exec_ops"]
```

### Codemode 보안 핵심: `parentToolCallId`로 모든 내부 호출을 감시한다 (`PI-13` · `PI-34`)

"모델이 QuickJS `codemode` 안에서 몰래 MCP 도구를 호출하면 보안 가드나 시크릿 마스킹이 뚫리지 않을까?"라는 질문에 대한 Pi의 답은 **아니오**입니다.

```text
  LLM ──► codemode({ code: "await tools.mcp__logs__get_trace(...)" })   [callId: "call_cm_1"]
            │
            ├─ 1) tool_call / tool_result 발화: toolName="codemode", parentToolCallId=undefined
            │
            └─ 2) 내부 MCP 호출 시마다 동일한 파이프라인 통과!
                  tool_call / tool_result 발화:
                    toolName="mcp__logs__get_trace"
                    parentToolCallId="call_cm_1"   ◀── 바깥 codemode 호출 ID 연결!
```

- [PI-13](../../../examples/pi/13-extension-dynamic-mcp/)은 `tool_call`에서 `event.parentToolCallId`가 바깥 `codemode` 호출 ID로 연결됨을 추적 로그로 증명합니다.
- [PI-34](../../../examples/pi/34-combined-incident-and-ci-platform/)는 `logs`·`metrics` MCP가 반환한 원문 API 키(`sk-live-*`)와 Bearer JWT가 `tool_result` 재귀 마스킹 훅에서 즉시 제거되어 QuickJS 결과·LLM 컨텍스트·세션 JSONL·HTML 내보내기 어디에도 원문이 남지 않음을 검증합니다.
- 또한 `registerMcpServer()` 직후 바로 `codemode`가 새 서버를 호출해도 Pi의 pending namespace 대기가 자동으로 연결 완료를 기다려 주므로 별도 `sleep`이 필요 없습니다([PI-24](../../../examples/pi/24-extension-dynamic-tools-and-mcp/)).

---

## 실전 MCP 장애 갤러리, 격리와 복구 (`PI-23`)

운영 환경에서 MCP 서버를 붙일 때 가장 자주 발생하는 5가지 장애 유형과 `pi 1.11.0`의 정확한 동작입니다([PI-23](../../../examples/pi/23-mcp-pitfalls-and-recovery/) 실증).

| 장애 유형 | 원인 | `pi 1.11.0` 동작 및 진단 | 해결책 |
|---|---|---|---|
| **1. 인라인 stdout 오염** (`print("DEBUG ", end="")`) | 개행 없는 출력이 JSON-RPC 응답 줄 앞에 붙어 프레임 파손 | `pi mcp list --json` `exit 1`, `state: "failed"` + `MCP request timed out`. *(참고: 줄바꿈(`\n`)으로 분리된 독립 비-JSON 로그 라인은 어느 정도 건너뛰는 복원력이 있으나 인라인 출력은 즉시 파손!)* | **모든 로그는 예외 없이 `sys.stderr`**로 출력 + `sys.stdout.reconfigure(encoding="utf-8")` |
| **2. 서버 기동 크래시** | 필수 환경 변수 누락 등으로 시작 직후 비정상 종료 | `sys.stderr`에 남긴 메시지(예: `FATAL: missing required DATABASE_URL`)가 `pi mcp list --json`의 `error` 필드에 그대로 캡처됨 | 시작 시 필수 환경 변수를 검사해 명확한 원인 메시지를 `sys.stderr`에 출력 후 종료 |
| **3. 레거시 `type: "sse"` 설정** | 구형 MCP SSE 전송 설정을 그대로 복사 | `pi mcp list --json`의 `errors` 배열에 거부 보고되며 해당 서버 건너뜀 | Streamable HTTP (`"url": "https://.../mcp"`)로 마이그레이션 |
| **4. 다중 서버 중 일부 고장** | 고장난 서버 3종(`polluted`, `crashing`, `legacy_sse`)이 정상 서버(`healthy`)와 혼재 | **장애 격리(Fault Isolation)**: 정상 서버(`healthy`)의 연결과 도구 실행은 전혀 차단되지 않음 | 정상 작업은 유지하면서 `pi mcp list --json`으로 실패 서버만 선별 수리 |
| **5. 도메인 오류 (`isError: true`)** | 없는 레코드 ID 조회 등 비즈니스 로직 오류 | `direct`에서는 세션 중단 없이 모델이 복구 힌트를 보고 다음 턴 재시도; `codemode`에서는 예외 없이 `{ isError: true, content }`로 정상 resolve | 프로세스를 죽이지 말고 `isError: true` + 다음 행동 힌트(`Available IDs: ...`) 반환 |

### 로컬 stdio MCP 핸드셰이크와 1초 단독 진단 명령

로컬 stdio MCP 서버는 stdin으로 JSON-RPC 2.0 한 줄을 받고 stdout으로 순수 JSON 한 줄을 돌려주는 프로세스입니다.

```text
  pi 1.11.0 (클라이언트)                            로컬 stdio MCP 서버
       │                                                    │
       ├── 1. initialize (id: 1) ──────────────────────────▶│
       │◀── result { protocolVersion, capabilities, ... } ──┤  ★ 첫 줄이 순수 JSON이어야 함!
       ├── 2. notifications/initialized (id 없음 → 무응답) ─▶│  ★ 알림에는 절대 응답 금지!
       ├── 3. tools/list · resources/list ─────────────────▶│
       │◀── 도구·리소스 카탈로그 반환 ───────────────────────┤
       └── 4. tools/call (direct 또는 codemode 내부) ──────▶│  ★ 로그는 전부 sys.stderr!
```

Pi를 거치지 않고 서버가 첫 줄에 순수 JSON-RPC 응답을 내는지 1초 만에 검증할 수 있습니다.

```bash
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"probe","version":"1"}}}\n' \
  | python3 my_mcp_server.py
```

첫 줄이 `{"jsonrpc":"2.0","id":1,"result":...}`로 깔끔하게 떨어지면 stdout 프레이밍은 정상입니다.

---

## 다음 단계

- [4장: TypeScript Extensions, TUI 커스터마이징과 Pi Packages](04-extensions-and-packages.md) — `ExtensionAPI` 전체 이벤트 레퍼런스, 내장 `read` 오버라이드, `context` 프루닝·컴팩션, 9대 위험 규칙 200+ 테스트, OKHSL 테마와 패키지 필터링
