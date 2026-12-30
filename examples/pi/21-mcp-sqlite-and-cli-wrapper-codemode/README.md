# PI-21: 듀얼 MCP 서버(읽기 전용 SQLite + 보안 CLI 래퍼) & Pi QuickJS `codemode` 단일 턴 교차 조인

- **난이도**: ★★★ · **모델**: 불필요 (`check.py` 가짜 LLM 검증) · **기준**: `pi 1.11.0`

## 목적

실무 에이전트가 가장 큰 효과를 내는 패턴은 **서로 다른 두 업무 시스템(데이터베이스 + 사내 CLI)을 읽기 전용 보안 경계로 감싼 뒤, QuickJS `codemode` 한 번으로 병렬 교차 분석(Join)** 하는 것입니다.

이 예제는 두 개의 순수 Python 표준 라이브러리 stdio MCP 서버를 `.pi/mcp.json`에 `exposure: "codemode"`로 연결하고, 단일 `codemode` 스크립트에서 `Promise.all`로 두 서버를 동시에 호출·조인합니다.

1. **`tickets` (`tickets_mcp.py`)**: SQLite 장애 티켓 DB를 `?mode=ro` URI + `PRAGMA query_only = ON` 이중 읽기 전용 잠금, `?` 파라미터 바인딩, `group_by` 화이트리스트, 상한(`MAX_LIMIT=20`)으로 보호합니다.
2. **`lintcli` (`lint_cli_mcp.py`)**: 독립 정적 분석 CLI(`checker.py`)를 래핑하면서 `shell=True` 금지, `-` 옵션 주입 거부 + `--` 구분자, 셸 메타문자(`; | & \` $`) 거부, `Path.resolve().relative_to(REPO_ROOT)` 경로 탈출 차단, 10초 타임아웃, 40줄 출력 상한을 적용합니다.
3. **단일 QuickJS `codemode` 병렬 조인**: `tools.mcp__tickets__search_tickets`, `tools.mcp__tickets__ticket_stats`, `tools.mcp__lintcli__list_files`를 첫 `Promise.all`로 병렬 조회한 뒤, 열린 티켓들의 `file_hint`에 대해 두 번째 `Promise.all`로 `tools.mcp__lintcli__scan_file`을 동시 실행해 조인된 요약 JSON만 LLM에 돌려줍니다.

## 핵심 설계 포인트 (`pi 1.11.0` QuickJS `codemode`)

| 항목 | 일반 `direct` 다중 호출 | `pi 1.11.0` `exposure: "codemode"` |
|---|---|---|
| 모델에 전달되는 MCP 도구 스키마 | 6개(`mcp__tickets__*` 3개 + `mcp__lintcli__*` 3개) 매 턴 전송 | **0개** (`codemode` 1개만 선언, 개별 MCP 스키마 미노출) |
| 호출 왕복 횟수 | 최소 4~5턴 (검색 → 통계 → 파일 목록 → 파일 2개 스캔) | **단일 `codemode` 1턴** (`Promise.all` 2단계 병렬 실행) |
| 반환값 구조 | 20 KB 초과 시 중간 절단 | `CallToolResult` 전체(`content`, `structuredContent`, `isError`)를 QuickJS가 직접 받아 집계 후 최소 JSON만 반환 |
| `isError: true` 처리 | direct 호출 시 도구 오류로 모델에 보고 | QuickJS에서는 예외로 던지지 않고 `{ isError: true, content }`로 **정상 resolve** → 스크립트 내 분기·복구 가능 |
| 스키마 위반(enum 오류 등) | 호출 거부 | QuickJS 내부에서 `Error`로 **reject** → `try / catch`로 포착 가능 |

## 파일 구성

```text
21-mcp-sqlite-and-cli-wrapper-codemode/
├── README.md
├── .pi/
│   └── mcp.json                 # tickets(${TICKETS_DB} env 확장) + lintcli(exposure: codemode)
├── seed_db.py                   # 결정적 장애 티켓 SQLite DB 생성기 (6건)
├── tickets_mcp.py               # 읽기 전용 SQLite stdio MCP 서버 (search_tickets, get_ticket, ticket_stats)
├── checker.py                   # 독립 정적 분석 CLI (NO-TIMEOUT, BARE-EXCEPT, SELECT-STAR, TODO-FIXME)
├── lint_cli_mcp.py              # checker.py 보안 래퍼 stdio MCP 서버 (scan_file, list_files, list_rules)
├── sample_repo/services/
│   ├── payment.py               # NO-TIMEOUT + BARE-EXCEPT (#1001, #1003과 연결)
│   ├── auth.py                  # SELECT-STAR + TODO-FIXME (#1002와 연결)
│   └── gateway.py               # 결함 0건 정상 대조군
└── check.py                     # 12개 항목 자동 검증 (임시 sb.root DB 사용, 레포 오염 없음)
```

## 실행 방법

### 1. 자동 검증 실행 (`pi 1.11.0` + `FakeLLM`)

```bash
python3 examples/pi/21-mcp-sqlite-and-cli-wrapper-codemode/check.py
```

### 2. 수동 체험

```bash
cd examples/pi/21-mcp-sqlite-and-cli-wrapper-codemode

# 1) 레포 밖에 임시 티켓 DB 생성
python3 seed_db.py --db /tmp/pi21-tickets.db

# 2) 실제 모델로 단일 codemode 교차 분석 실행
TICKETS_DB=/tmp/pi21-tickets.db pi --approve -p \
  "열린(open) 장애 티켓을 조회하고 각 티켓의 file_hint 파일을 lintcli로 병렬 스캔해서 결함 규칙과 교차 조인해줘."
```

## 기대 결과

1. **보안 방어**:
   - `lint_cli_mcp.py`는 `--list-rules`(옵션 주입), `../../etc/passwd`(경로 탈출), `/etc/passwd`(절대 경로), `services/payment.py; echo PWNED`(셸 메타문자)를 모두 `isError: true`로 차단합니다.
   - `tickets_mcp.open_readonly()`는 `DELETE FROM tickets`와 `CREATE TABLE` 시도를 모두 `sqlite3.OperationalError`로 차단합니다.
2. **단일 `codemode` 교차 조인 요약 JSON**:

```json
{
  "total_open": 2,
  "repo_file_count": 3,
  "severity_counts": { "SEV2": 2, "SEV3": 2, "SEV1": 1, "SEV4": 1 },
  "correlated": [
    {
      "ticket_id": 1001,
      "service": "payment",
      "severity": "SEV1",
      "file": "services/payment.py",
      "lint_count": 2,
      "rules": ["NO-TIMEOUT", "BARE-EXCEPT"]
    },
    {
      "ticket_id": 1002,
      "service": "auth",
      "severity": "SEV2",
      "file": "services/auth.py",
      "lint_count": 2,
      "rules": ["TODO-FIXME", "SELECT-STAR"]
    }
  ]
}
```

## 실전 함정 및 주의사항

- **Pi의 `mcp__<server>__<tool>` 식별자 규칙**: `codemode` 내부에서 MCP 도구는 항상 `tools.mcp__<서버명>__<도구명>(args)` 형태로 호출하며, 반환값은 `CallToolResult` 객체(`content`, `structuredContent`, `isError`)입니다. 서버가 `structuredContent`를 함께 내려주면 `JSON.parse()` 없이도 바로 객체로 다룰 수 있습니다.
- **`.pi/mcp.json`의 `${TICKETS_DB}` 환경변수 치환**: `pi`는 `env` 항목의 `${VAR}`를 실행 시점 환경변수로 치환하며, 해당 환경변수가 미설정이면 서버 연결 단계에서 즉시 실패(fail-fast)합니다. 테스트나 실무 스크립트에서는 반드시 DB 파일을 저장소 밖 임시/데이터 디렉터리에 두고 `TICKETS_DB`로 주입하세요.
- **MCP `isError: true` vs 입력 스키마 위반의 차이**: QuickJS `codemode`에서 서버가 `isError: true`를 반환하면 Promise는 **resolve**되므로 `if (res.isError)`로 분기해야 합니다. 반대로 `inputSchema`의 `enum`/필수 필드 위반은 Pi가 서버로 보내기 전에 검증해 Promise를 **reject**하므로 `try / catch`로 처리합니다.
