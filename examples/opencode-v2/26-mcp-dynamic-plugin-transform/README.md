# V2-26: `ctx.mcp.transform` 동적 MCP 등록·변형과 `ctx.mcp.list()` 인트로스펙션

- **난이도**: ★★★ · **모델**: 불필요 · **기준**: `opencode v2.6.7` · **v2 전용 심화 기능**

## 목적

정적 `opencode.jsonc` 파일만으로는 프로젝트마다 다른 서비스 이름·리전·자격증명에 맞춰 MCP 서버 구성을 유연하게 바꾸기 어렵습니다.
OpenCode v2 플러그인의 **`ctx.mcp.transform`**, **`ctx.mcp.reload()`**, **`ctx.mcp.list()`**를 조합하면 런타임에 워크스페이스를 탐지해 MCP 서버 레지스트리를 프로그래밍 방식으로 제어할 수 있습니다.

이 예제는 다음 네 가지를 실제 `opencode v2.6.7` 바이너리로 검증합니다.

1. **`reg.set(name, def)`**: `service-manifest.json`이 있는 프로젝트에서만 `dyn_workspace` 로컬 stdio MCP 서버를 동적으로 등록하고 워크스페이스 메타데이터를 환경변수로 주입합니다.
2. **`reg.update(name, fn)`**: `opencode.jsonc`에 선언된 `static_info` 서버의 `environment`를 제자리(in-place)에서 보강합니다.
3. **`reg.remove(name)`**: 더 이상 사용하지 않는 `legacy_stub` 서버를 레지스트리에서 제거합니다.
4. **`ctx.mcp.list()`**: 실행 시점에 실제 연결된 서버 목록과 상태(`connected`)를 조회해 감사 로그(`logs/mcp-transform.jsonl`)로 남깁니다.

## v1 대비 변화와 핵심 개념

| 항목 | opencode v1 | opencode v2 (`v2.6.7`) |
|---|---|---|
| MCP 서버 정의 | 정적 `opencode.json`만 지원 | 정적 `opencode.jsonc` + 플러그인 `ctx.mcp.transform(reg)` 동적 조작 |
| 레지스트리 메서드 | 없음 | `reg.list()`, `reg.get(name)`, `reg.set(name, def)`, `reg.update(name, fn)`, `reg.remove(name)` |
| 서버 상태 인트로스펙션 | 플러그인 API 없음 | `await ctx.mcp.list()` → `{ location, data: [{ name, status: { status } }] }` |
| 코드 모드 연동 | 개별 도구 스키마 직접 노출 | 동적 등록 서버도 자동으로 Code Mode `tools.<서버>.<도구>()`에 편입 |

### 레지스트리 메서드 이름 주의 (`reg.add`가 아니라 `reg.set`)

- `ctx.tool.transform`은 `reg.add(...)`를 사용하지만, **`ctx.mcp.transform`은 이름 기반 맵이므로 `reg.set(name, def)`**를 사용합니다.
- `ctx.mcp.transform(...)` 등록 직후 **`await ctx.mcp.reload()`**를 호출해야 초기 설정 로드 이후에도 새 MCP 정의가 레지스트리에 반영됩니다.

## 파일 구성

```text
26-mcp-dynamic-plugin-transform/
├── README.md                              # 이 문서
├── opencode.jsonc                         # 정적 서버 2개: static_info, legacy_stub
├── service-manifest.json                  # 워크스페이스 감지 마커 (orders-api / ap-northeast-2)
├── mcp_server.py                          # 재사용 가능한 로컬 stdio MCP 서버
├── .opencode/plugins/dynamic-mcp.ts       # ctx.mcp.transform + reload + ctx.mcp.list 플러그인
└── check.py                               # 긍정(매니페스트 있음)·부정(매니페스트 없음) 검증
```

## 실행 방법

```bash
cd examples/opencode-v2/26-mcp-dynamic-plugin-transform
python3 check.py
```

실제 모델과 함께 시험해 보려면 프로젝트 폴더에서 아래처럼 실행할 수 있습니다:

```bash
opencode run --standalone --auto "dyn_workspace와 static_info의 describe_runtime 결과를 비교해 줘"
```

## 기대 결과

`python3 check.py` 실행 결과:

```text
[PASS] 매니페스트가 있는 워크스페이스에서 opencode run 정상 종료
[PASS] reg.set으로 동적 등록된 dyn_workspace가 Code Mode에서 호출되어 orders-api/ap-northeast-2 반환
[PASS] reg.update로 변형된 static_info가 기존 역할(static-from-config)과 주입 태그(mutated-via-reg-update)를 모두 유지
[PASS] reg.remove로 제거된 legacy_stub 호출 시 Unknown tool로 차단됨
[PASS] transform 로그에 변환 전(static_info, legacy_stub) -> 변환 후(static_info, dyn_workspace) 기록됨
[PASS] ctx.mcp.list()에 dyn_workspace와 static_info가 connected로 조회되고 legacy_stub는 제외됨
[PASS] 매니페스트 없는 워크스페이스에서도 opencode run 정상 종료
[PASS] 매니페스트 없을 때 static_info는 reg.update 적용 상태로 동작하고 dyn_workspace는 미등록(Unknown tool)
[PASS] 매니페스트 없을 때 ctx.mcp.list()에는 static_info만 connected이고 dyn_workspace/legacy_stub는 없음
== 9 checks, 0 failed, 0 warnings
```

`logs/mcp-transform.jsonl`에 기록되는 인트로스펙션 스냅샷 예시:

```json
{"kind":"mcp.transform","manifestFound":true,"beforeServers":["static_info","legacy_stub"],"afterServers":["static_info","dyn_workspace"]}
{"kind":"mcp.list","triggerTool":"execute","servers":[{"name":"dyn_workspace","status":"connected"},{"name":"static_info","status":"connected"}]}
```

## 실전 함정과 주의사항

1. **`setup()` 직후 `ctx.mcp.list()`는 빈 배열(`data: []`)을 반환할 수 있습니다**:
   v2.6.7은 MCP 서버 연결을 세션/도구 준비 시점까지 지연(lazy) 실행합니다. 따라서 연결 완료 상태를 확인하려면 `setup()` 안이 아니라 `ctx.tool.hook("execute.before" | "execute.after")` 또는 세션 턴 내부에서 `await ctx.mcp.list()`를 호출해야 합니다.
2. **`ctx.mcp.reload()` 누락 주의**:
   `ctx.mcp.transform(...)` 콜백만 등록하고 `reload()`를 부르지 않으면, 이미 구성된 캐시 때문에 첫 실행에서 동적 서버가 보이지 않거나 `pending`에 머물 수 있습니다. `transform()` 등록 직후 `await ctx.mcp.reload()`를 습관화하세요.
3. **로컬 서버 경로는 절대경로(`path.join(ctx.location.directory, ...)`)로 지정하세요**:
   공유 백그라운드 서비스 모드에서는 작업 디렉터리가 달라질 수 있으므로, 동적 등록 `command` 인자에는 `ctx.location.directory` 기준 절대경로를 넘기는 편이 안전합니다.
4. **환경변수 키 이름(`environment`)과 `timeout` 스키마 주의**:
   `reg.set`과 `reg.update`에서 로컬 MCP 서버 환경변수 키는 `env`가 아니라 `opencode.jsonc` 스키마와 동일한 `environment`입니다. 또한 `opencode.jsonc`에서는 `"timeout": 4000`처럼 숫자를 쓸 수 있지만(자동 정규화됨), `reg.set()`은 정규화 이후 내부 스키마를 검증하므로 `timeout`에 숫자를 넘기면 `SchemaError`로 transform 전체가 중단됩니다. 동적 등록 시에는 `timeout`을 생략하거나 `{ startup, catalog, execution }` 객체 형태로 전달하세요.
