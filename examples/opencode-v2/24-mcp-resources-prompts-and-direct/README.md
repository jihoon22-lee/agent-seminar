# V2-24: MCP `resources`·`prompts`, Direct Mode(`codemode: false`) vs Code Mode, `disabled: true` 및 도구별 `deny`

- **난이도**: ★★★ · **모델**: 불필요 (`check.py` 가짜 LLM 검증) · **기준**: opencode v2.6.7

## 목적

MCP 서버는 도구(`tools`) 외에도 읽기 전용 참고 자료(**`resources`**, URI 템플릿 포함)와 재사용 가능한 요청 템플릿(**`prompts`**)을 제공합니다.
또한 실무에서 여러 MCP 서버를 붙이면 **서버 단위 비활성화**, **위험 도구만 골라 막기(`deny`)**, **Code Mode vs Direct Mode 선택**이 필수입니다.

이 예제는 실제 `opencode v2.6.7` 바이너리의 OpenAPI 스키마와 런타임을 프로빙해 확인한 **v2.6.7의 정확한 MCP 동작**을 10개 검증 항목으로 증명합니다.

## v1 대비 변화 & 핵심 개념 (v2.6.7 실증)

| 항목 | OpenCode v1.19.5 (M7 / M8) | OpenCode v2.6.7 (V2-24) |
|---|---|---|
| 서버 비활성화 키 | `mcp.<name>.enabled: false` | **`mcp.servers.<name>.disabled: true`** (`enabled: false`는 무시되어 서버가 그대로 연결됨!) |
| 도구 노출 모드 | 항상 Direct Mode (`<서버>_<도구>` 직접 노출) | 기본 **Code Mode(`execute`)**, 서버별 **`"codemode": false`**로 Direct Mode 선택 가능 |
| MCP Resources 도구 | 내장 최상위 도구 `list_mcp_resources`, `read_mcp_resource` | Code Mode 내부 **`tools.opencode.list_mcp_resources`**, **`tools.opencode.read_mcp_resource`**로 이동 |
| MCP Prompts 등록 | `/서버:프롬프트` 슬래시 명령 (`GET /command`) | 동일하게 `<서버>:<프롬프트>` 명령으로 등록 (`ctx.command.list()`, `GET /api/command`) |
| Prompts 인자 전달 | **v1 버그/제약**: `prompts/get`에 리터럴 `"$1"`을 보내 서버가 실제 값을 못 봄 | **v2 개선**: `prompts/get`에 **실제 사용자 인자(`{"ticket_id": "INC-4242"}`)를 그대로 전달!** |
| 도구별 차단 규칙 | `"permission": { "ops_danger_*": "deny" }` | `"permissions": [{ "action": "ops_danger_*", "resource": "*", "effect": "deny" }]` (Code Mode·Direct Mode 양쪽 모두 강제 차단) |
| `opencode run --command` | `--command runbooks:incident-report INC-1` 지원 | `--command` 플래그 제거 → TUI `/runbooks:incident-report`, `POST /api/session/{id}/command`, 플러그인 `ctx.session.command()` 사용 |

## 파일 구성

```text
24-mcp-resources-prompts-and-direct/
├── README.md
├── opencode.jsonc                      # runbooks(Code Mode), ops_direct(codemode:false), legacy_off(disabled:true) + permissions deny
├── server.py                           # tools + resources(+templates) + prompts 모두 구현한 stdio MCP 서버
├── runbooks/
│   ├── payment-restart.md              # runbook://payment/restart
│   ├── db-failover.md                  # runbook://database/failover
│   └── cache-flush.md                  # runbook://cache/flush
├── .opencode/plugins/
│   └── mcp-inspector.ts                # ctx.mcp.list() / ctx.command.list() / ctx.session.command() 관측 플러그인
└── check.py                            # 10개 항목 자동 검증 (positive + negative + v1 스키마 함정 재현)
```

## 실행 방법

### 1. 자동 검증 실행 (`opencode v2.6.7` 실 바이너리 + `FakeLLM`)

```bash
python3 examples/opencode-v2/24-mcp-resources-prompts-and-direct/check.py
```

### 2. 서버 단독 프로토콜 확인 (모델 불필요)

```bash
cd examples/opencode-v2/24-mcp-resources-prompts-and-direct
printf '%s\n' \
  '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25"}}' \
  '{"jsonrpc":"2.0","id":2,"method":"resources/list"}' \
  '{"jsonrpc":"2.0","id":3,"method":"prompts/list"}' \
  | python3 server.py
```

### 3. 실제 모델로 리소스 읽기 체험

```bash
cd examples/opencode-v2/24-mcp-resources-prompts-and-direct
opencode run --auto "runbooks MCP 서버의 리소스 목록에서 결제 재시작 런북을 읽어 첫 단계를 알려줘."
```

## 기대 결과

1. **Direct Mode vs Code Mode 공존**:
   - `ops_direct` (`"codemode": false`)의 `ops_direct_service_status`는 모델 `tools` 배열에 최상위 도구로 직접 노출됩니다.
   - `runbooks` (기본 Code Mode)의 `service_status`는 최상위 `tools` 배열에 노출되지 않고 `execute` 내부의 `tools.runbooks.service_status(...)`로만 호출됩니다.
2. **양쪽 모드 모두에서 `permissions` `deny` 강제**:
   - Direct Mode: `ops_direct_danger_purge`는 도구 목록에서 제외되며 호출 시 `No tool named "ops_direct_danger_purge"` 오류를 반환합니다.
   - Code Mode: `tools.runbooks.danger_purge`는 `search({ namespace: "runbooks" })`와 실행 모두에서 제외되며(`Unknown tool 'runbooks.danger_purge'`), MCP 서버로 `tools/call` 자체가 전송되지 않습니다.
3. **MCP Resources (`tools.opencode.*`)**:
   - `await tools.opencode.list_mcp_resources({ server: "runbooks" })`가 3개 런북과 URI 템플릿 `runbook://{service}/restart`를 반환합니다.
   - `await tools.opencode.read_mcp_resource({ server: "runbooks", uri: "runbook://payment/restart" })`가 마크다운 본문(`[RUNBOOK:PAYMENT-RESTART-DRAIN-30S]`)을 반환합니다.
4. **MCP Prompts (v2 실제 인자 전달)**:
   - `ctx.command.list()`에 `runbooks:incident-report`, `runbooks:review-checklist`가 등록됩니다.
   - `runbooks:incident-report`에 `INC-4242`를 넘겨 실행하면 MCP 서버의 `prompts/get`이 리터럴 `"$1"`이 아닌 **`{"ticket_id": "INC-4242"}`**를 수신하고, 펼쳐진 본문(`[INCIDENT-REPORT:INC-4242]`)이 모델 메시지로 전달됩니다.
5. **`disabled: true` vs `enabled: false` 대조**:
   - `"disabled": true`인 `legacy_off`는 자식 프로세스 자체가 실행되지 않고 `ctx.mcp.list()`에 `status: "disabled"`로 나타납니다.
   - 반대로 v1 습관대로 `"enabled": false`만 적으면 v2.6.7이 무시해 서버가 `connected`로 기동됩니다(`check.py` 10번 항목에서 직접 재현).

## 실전 함정 및 주의사항

- **가장 흔한 마이그레이션 버그 (`enabled: false` → `disabled: true`)**: v1의 `mcp.<name>.enabled: false`를 v2 `mcp.servers.<name>`으로 그대로 옮기면 에러 없이 무시되어 끈 줄 알았던 서버가 계속 실행됩니다. v2 네이티브 스키마(`Mcp.LocalConfigEncoded` / `Mcp.RemoteConfigEncoded`)에서는 반드시 **`"disabled": true`**를 사용하세요.
- **Direct Mode는 꼭 필요한 서버에만**: `"codemode": false`는 소수(1~3개)의 핵심 도구를 모델이 `execute` 없이 바로 부르게 하고 싶을 때 유용하지만, 도구가 많은 서버에 켜면 매 요청마다 스키마 토큰이 커집니다. 기본값(`codemode: true`)을 유지하는 것이 v2의 권장 패턴입니다.
- **MCP 리소스 도구를 찾을 때**: v1에서 쓰던 최상위 `list_mcp_resources` / `read_mcp_resource`를 찾지 말고, v2에서는 `execute` 안의 `tools.opencode.list_mcp_resources` / `tools.opencode.read_mcp_resource`를 사용하세요.
- **v2 프로토콜 협상 프로브(`server/discover`)**: v2.6.7 클라이언트는 기본 `protocol: "auto"` 모드에서 `initialize` 직전에 `server/discover`(MCP 2026-07-28 확장 프로브)를 먼저 보냅니다. 직접 작성한 stdio MCP 서버가 알 수 없는 메서드에 `-32601 method not found`를 정상 JSON-RPC 오류로 응답하면 자동으로 `initialize`(`2025-11-25`)로 폴백합니다. (프로브 자체를 생략하려면 서버 설정에 `"protocol": "legacy"`를 지정할 수 있습니다.)
