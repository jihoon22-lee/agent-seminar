# PI-23: 실전 MCP 트러블슈팅, 장애 격리, `isError` 복구 및 4종 `exposure` 대조

- **난이도**: ★★☆ · **모델**: 불필요 (`check.py` 가짜 LLM 검증) · **기준**: `pi 1.11.0`

## 목적

MCP 서버를 운영 환경에 도입할 때 가장 자주 겪는 4가지 장애·오설정 시나리오를 로컬에서 재현하고, `pi 1.11.0`이 이를 어떻게 진단·격리·복구하는지 검증합니다.

1. **(a) stdout 오염 및 크래시 진단**:
   - `polluted_mcp.py` (`--mode stdout-corrupt`): 개행 없는 디버그 출력(`print("DEBUG: boot-banner ", end="")`)이 JSON-RPC 응답 프레임 앞부분을 오염시켜 `pi mcp list --json`이 `exit 1` + `state: "failed"` + timeout 진단 오류를 반환합니다.
   - `polluted_mcp.py` (`--mode crash`): 기동 실패 시 `sys.stderr`에 남긴 `FATAL: missing required DATABASE_URL` 메시지가 `pi mcp list --json`의 `error` 필드에 그대로 캡처됩니다.
   - 레거시 `"type": "sse"` 설정 항목은 `errors` 배열에 거부 보고되며 건너뜁니다.
2. **(b) 다중 서버 장애 격리(Fault Isolation)**:
   - 고장난 서버 3종(`polluted`, `crashing`, `legacy_sse`)이 같은 `mcp.json`에 섞여 있어도, 정상 서버(`healthy`)의 연결과 도구 실행(`ping`, `lookup_record`, `batch_metrics`, `audit_snapshot`)은 전혀 차단되지 않습니다.
3. **(c) MCP `isError: true` 무중단 복구 (`direct` vs `codemode`)**:
   - **`direct` 호출**: `lookup_record({ id: "REC-999" })`가 `isError: true`와 함께 복구 힌트(`Available IDs: REC-001, REC-002`)를 돌려줘도 세션이 중단되지 않으며, 모델이 다음 턴에 `REC-001`로 재시도해 정상 복구합니다.
   - **`codemode` 호출**: QuickJS 내부에서 `isError: true` 응답은 예외를 던지지 않고 `{ isError: true, content }` 객체로 정상 resolve되므로, 스크립트 안에서 `if (res.isError)` 분기로 안전하게 처리할 수 있습니다.
4. **(d) 4종 `exposure` 대조 (`direct` / `codemode` / `deferred` / `hidden`)**:
   - `hidden`으로 지정된 위험 도구(`danger_reset`)는 LLM `tools` 스키마, `searchTools()`, `tool_search`, 그리고 QuickJS `codemode` 직접 호출 모두에서 완전히 차단되며, 설정을 `direct` 등으로 변경해야만 도달 가능합니다.

## 4종 `exposure` 동작 대조표 (`pi 1.11.0`)

| `exposure` | 초기 LLM `tools` 선언 | `codemode` 호출 가능 | `tool_search` 적재 가능 | 예제 도구 (`healthy_mcp.py`) |
|---|---|---|---|---|
| `direct` | **예** | 예 | 불필요 (이미 선언됨) | `ping`, `lookup_record` |
| `codemode` (기본) | 아니오 | **예** | 예 | `batch_metrics` |
| `deferred` | 아니오 | 예 | **예** (다음 턴 `tools`에 동적 추가) | `audit_snapshot` |
| `hidden` | **아니오** | **아니오 (거부)** | **아니오 (검색 제외)** | `danger_reset` |

## 파일 구성

```text
23-mcp-pitfalls-and-recovery/
├── README.md
├── polluted_mcp.py   # 고장 재현 stdio 서버 (--mode stdout-corrupt / --mode crash)
├── healthy_mcp.py    # 모범 stdio 서버 (로깅은 sys.stderr 전용, isError 힌트, 5개 도구)
└── check.py          # 11개 항목 자동 검증 (stdout 오염 + 장애 격리 + isError 복구 + 4종 exposure)
```

## 실행 방법

```bash
python3 examples/pi/23-mcp-pitfalls-and-recovery/check.py
```

## 실전 함정 및 주의사항

- **stdio MCP 서버의 로깅은 반드시 `sys.stderr`로**:
  - `pi 1.11.0`의 stdio JSON-RPC 리더는 줄바꿈(`\n`)으로 분리된 비-JSON 로그 라인은 어느 정도 건너뛰는 복원력을 갖고 있지만, 개행 없는 출력(`print(..., end="")`)이나 버퍼가 섞인 stdout 쓰기가 JSON-RPC 응답 줄 자체에 붙으면 응답 프레임이 깨져 `MCP request timed out`으로 실패합니다.
  - 또한 `sys.stderr`에 남긴 오류 로그는 크래시 시 `pi mcp list --json`의 `error` 필드와 `/mcp` 상세 화면에 자동 표시되므로, 모든 진단은 항상 `file=sys.stderr`로 출력하세요.
- **위험 도구는 프롬프트 지시 대신 `toolExposure: { "danger_*": "hidden" }`로 차단**:
  - 시스템 프롬프트에 "삭제 도구를 부르지 마라"고 적는 것보다 `mcp.json`에서 `"hidden"`으로 설정하면 모델 선언, `tool_search`, QuickJS `codemode` 경로 전체에서 원천 차단됩니다.
- **오류 메시지에 다음 행동 힌트를 포함하라**:
  - `isError: true` 응답을 `"not found"` 한 단어로 끝내지 않고 `"Available IDs: REC-001, REC-002"`처럼 복구 단서를 함께 반환하면 에이전트가 추가 탐색 없이 다음 턴에 즉시 복구할 수 있습니다.
