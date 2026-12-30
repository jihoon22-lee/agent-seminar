# PI-22: QuickJS `codemode` 심층 메커니즘 — 런타임 탐색, `store()`/`load()` 트랜잭션, 오류 복구 및 스키마 페이로드 정량 비교

- **난이도**: ★★★ · **모델**: 불필요 (`check.py` 가짜 LLM 검증) · **기준**: `pi 1.11.0`

## 목적

`pi 1.11.0`의 QuickJS `codemode` 샌드박스가 단순한 스크립트 실행기를 넘어 **대규모 MCP 도구 생태계의 컨텍스트 비용 절감과 다중 턴 상태 관리**를 어떻게 해결하는지 심층 검증합니다.

1. **런타임 도구 탐색 API**: `codemode`·`deferred` 도구는 LLM 요청에 선언되지 않지만, 스크립트 안에서 `api()`, `searchTools()`(BM25), `describeTool()`, `describeNamespace()`, `ALL_TOOLS`로 즉시 탐색할 수 있으며, `deferred` 도구는 모델의 `tool_search` 호출로 다음 턴 `tools` 배열에 동적 적재됩니다.
2. **트랜잭션 `store()` / `load()` 상태 공유**: 여러 `codemode` 턴에 걸쳐 JSON 상태(ID, 커서, 요약)를 유지하고 `store(key, undefined)`로 삭제합니다. 특히 **실패한 스크립트의 `store()` 쓰기는 자동 폐기(롤백)** 되어 세션 상태가 오염되지 않습니다.
3. **세션 탄력성과 오류 복구**: QuickJS 런타임 `throw`, 존재하지 않는 MCP 도구 호출, 잘못된 위치의 `// @options` 지시어 등 3가지 실패가 연속 발생해도 `Script failed`와 부분 출력(`text(...)`)만 깔끔히 반환하고 세션은 죽지 않은 채 다음 턴을 정상 이어갑니다.
4. **스키마 페이로드 정량 비교**: 16개 엔터프라이즈 도구를 가진 MCP 서버(`enterprise_mcp.py`)로 `direct` 모드와 `codemode` 모드에서 실제 LLM으로 전송되는 `tools` 배열의 바이트 크기를 직접 계측합니다.

## 실측 페이로드 비교 (`pi 1.11.0`, 16개 MCP 도구)

| 노출 설정 | LLM 요청 `tools` 개수 | MCP 개별 스키마 수 | `tools` JSON 크기 | 절감 효과 |
|---|---:|---:|---:|---:|
| `exposure: "direct"` | 20개 (내장 4 + MCP 16) | 16개 | **11,437 B** | 기준 |
| `exposure: "codemode"` (`deploy_*`=`deferred`) | 6개 (내장 4 + `codemode` + `tool_search`) | **0개** | **5,437 B** | **-6,000 B (-52.5%)** |

> MCP 서버·도구가 50~100개로 늘어나도 `codemode` 모드의 `tools` 배열 크기는 약 5.4 KB로 **상수(`O(1)`)** 유지되는 반면, `direct` 모드는 도구 수에 비례해 매 턴 컨텍스트와 비용이 선형(`O(N)`) 증가합니다.

## QuickJS `codemode` 탐색·상태·제약 레퍼런스

| 전역 / 기능 | 역할 및 주의점 |
|---|---|
| `await api(namespace \| tool \| { query, namespace?, limit? })` | 네임스페이스·도구 시그니처를 압축 TypeScript로 조회. 연결 중인 MCP 서버(pending namespace)를 자동 대기 |
| `await searchTools(query, { limit?, namespace? })` | BM25 관련도 순으로 호출 가능 도구 검색 (`{ name, description }[]`) |
| `await describeTool(name)` / `await describeNamespace(name)` | 개별 도구 전체 명세 및 서버 `instructions`·도구 목록 조회 |
| `ALL_TOOLS` | 워커 시작 시점의 호출 가능 도구 스냅샷 배열 (첫 턴 백그라운드 연결 전에는 아직 연결되지 않은 MCP 도구가 없을 수 있음) |
| `store(key, value)` / `load(key)` | 성공한 스크립트에서만 `codemode-store` 세션 엔트리로 영속화(키당 최대 256 KB, 전체 1 MB). `undefined` 저장 시 삭제 |
| `// @options: {"max_output_tokens": 500, "timeout_ms": 15000}` | **반드시 스크립트 첫 줄**에만 배치 가능(중간 줄에 두면 실행 전 즉시 오류) |
| VM 메모리·타이머 제약 | QuickJS VM 256 MB 제한, Node API/파일시스템/네트워크/타이머 없음, 동시 워커 기본 2개(`PI_CODEMODE_MAX_WORKERS`), 중첩 `codemode` 금지 |

## 파일 구성

```text
22-codemode-discovery-and-limits/
├── README.md
├── enterprise_mcp.py   # 4도메인(billing/deploy/incident/audit) x 4도구 = 16개 stdio MCP 서버
└── check.py            # 10개 항목 자동 검증 (페이로드 계측 + 탐색 + 롤백 + 오류 복구 + tool_search)
```

## 실행 방법

```bash
python3 examples/pi/22-codemode-discovery-and-limits/check.py
```

## 실전 함정 및 주의사항

- **첫 턴 `ALL_TOOLS` vs `await api("enterprise")`**: `pi 1.11.0`은 `direct` 도구가 없는 `codemode`/`deferred` 서버를 백그라운드에서 비동기 연결합니다. 따라서 첫 `codemode` 워커가 뜰 때 정적 스냅샷인 `ALL_TOOLS`에는 아직 연결 전인 서버의 도구가 비어 있을 수 있습니다. 첫 턴에는 반드시 `await api("<server>")`나 `await describeNamespace("<server>")`처럼 pending namespace를 대기하는 비동기 탐색 함수를 사용하세요.
- **부분 출력 보존과 비원자적 도구 호출**: 스크립트 도중 예외가 나면 `store()` 기록은 롤백되고 예외 직전의 `text()` 출력은 보존되지만, 예외 이전에 이미 실행된 외부 도구 호출(side-effect)은 되돌려지지 않으며 결과 말미에 `Tool calls made before the failure (they are not undone)` 안내가 붙습니다.
- **옵션 헤더 위치**: `// @options: {...}`는 주석이나 빈 줄 없이 스크립트의 **1번 줄**이어야 합니다. 2번 줄 이후에 등장하면 `codemode`가 실행 전에 즉시 거부합니다.
