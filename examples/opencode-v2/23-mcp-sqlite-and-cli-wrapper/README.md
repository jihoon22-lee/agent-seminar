# V2-23: 듀얼 MCP 서버(읽기 전용 SQLite + 보안 CLI 래퍼) & Code Mode 단일 턴 교차 상관 분석

- **난이도**: ★★★ · **모델**: 불필요 (`check.py` 가짜 LLM 검증) · **기준**: opencode v2.6.7

## 목적

OpenCode v2의 **MCP Code Mode(`execute` 도구)**가 가장 빛나는 순간은 **서로 다른 두 업무 시스템의 MCP 서버 데이터를 조합(Join)**할 때입니다.
이 예제는 v1의 실전 MCP 패턴 두 가지(M6 읽기 전용 SQLite 티켓 DB + M13 기존 CLI 안전 래핑)를 순수 Python 표준 라이브러리 서버 두 개로 구현하고, v2 Code Mode에서 **단 한 번의 `execute` JS 호출**로 교차 상관 분석을 끝내는 패턴을 보여 줍니다.

1. **`tickets` (`tickets_mcp.py`)**: SQLite 장애 티켓 DB를 `?mode=ro` + `PRAGMA query_only = ON` 이중 잠금, 파라미터 바인딩, 허용 목록 화이트리스트, 상한(`MAX_LIMIT=20`)으로 안전하게 조회합니다.
2. **`lintcli` (`lint_cli_mcp.py`)**: 독립 정적 분석 CLI(`checker.py`)를 감싸면서 셸 미사용(`shell=True` 금지), `-` 옵션 주입 차단, `Path.resolve().relative_to()` 경로 탈출·심볼릭 링크 차단, 타임아웃(10초), 출력 줄 수 제한을 강제합니다.
3. **단일 턴 교차 상관 분석**: `execute` 내부 JS가 `tools.tickets.search_tickets({ status: "open" })` 결과의 `file_hint`를 받아 `Promise.all`로 `tools.lintcli.scan_file(...)`을 병렬 호출하고, 두 결과를 조인한 요약 JSON만 모델 컨텍스트에 돌려줍니다.

## v1 대비 변화 & 핵심 개념

| 항목 | OpenCode v1 (M6 / M13) | OpenCode v2.6.7 (V2-23) |
|---|---|---|
| 설정 구조 | `"mcp": { "tickets": {...}, "lintcli": {...} }` | `"mcp": { "servers": { "tickets": {...}, "lintcli": {...} } }` |
| 모델 도구 노출 | 6개 도구 스키마(`tickets_*` 3개 + `lintcli_*` 3개)가 매 턴 전체 전송 | **`execute` 1개만 노출** (서버가 늘어나도 프롬프트 토큰 증가 억제) |
| 멀티 서버 조인 | 최소 4~5턴 왕복(검색 → 통계 → 파일1 스캔 → 파일2 스캔) + 중간 원시 JSON 누적 | **단일 `execute` 1턴**에서 `Promise.all` 병렬 호출 + 필요한 필드만 조인해 반환 |
| 보안 경계 | MCP 서버 자체 입력 검증 + SQLite 읽기 전용 | 동일(Code Mode 안에서도 MCP 서버의 입력 검증·권한 평가가 그대로 유지됨) |

## 파일 구성

```text
23-mcp-sqlite-and-cli-wrapper/
├── README.md
├── opencode.jsonc               # mcp.servers에 tickets, lintcli 두 로컬 stdio 서버 등록
├── seed_db.py                   # 결정적 장애 티켓 SQLite DB 생성기 (6건)
├── tickets_mcp.py               # 읽기 전용 SQLite MCP 서버 (search_tickets, get_ticket, ticket_stats)
├── checker.py                   # 독립 정적 분석 CLI (NO-TIMEOUT, BARE-EXCEPT, SELECT-STAR, TODO-FIXME)
├── lint_cli_mcp.py              # checker.py 보안 래퍼 MCP 서버 (scan_file, list_files, list_rules)
├── sample_repo/services/
│   ├── payment.py               # NO-TIMEOUT + BARE-EXCEPT 결함 포함 (#1001, #1003과 연결)
│   ├── auth.py                  # SELECT-STAR + TODO-FIXME 결함 포함 (#1002와 연결)
│   └── gateway.py               # 결함 0건 정상 대조군
└── check.py                     # 11개 항목 자동 검증 (임시 샌드박스 DB 사용, 레포 오염 없음)
```

## 실행 방법

### 1. 자동 검증 실행 (`opencode v2.6.7` 실 바이너리 + `FakeLLM`)

```bash
python3 examples/opencode-v2/23-mcp-sqlite-and-cli-wrapper/check.py
```

### 2. 직접 체험해 보기

```bash
cd examples/opencode-v2/23-mcp-sqlite-and-cli-wrapper

# 1) 임시 경로에 티켓 DB 생성 (레포에 남기지 않으려면 /tmp 사용)
python3 seed_db.py --db /tmp/demo-tickets.db

# 2) 실제 모델로 단일 턴 상관 분석 요청
TICKETS_DB=/tmp/demo-tickets.db opencode run --auto \
  "열린(open) 장애 티켓을 조회하고, 각 티켓의 file_hint 파일을 lintcli로 스캔해서 원인이 될 만한 정적 분석 결함과 매핑해줘."
```

## 기대 결과

1. **보안 방어 검증**:
   - `tickets_mcp.open_readonly()`는 `DELETE FROM tickets`를 `sqlite3.OperationalError`로 즉시 차단합니다.
   - `lint_cli_mcp.py`는 `--list-rules`(옵션 주입), `../../etc/passwd`(경로 탈출), `/etc/passwd`(절대 경로), `services/payment.py; echo PWNED`(셸 메타문자)를 모두 `isError: true`로 거부합니다.
2. **Code Mode 단일 `execute` 교차 상관 분석 결과**:

```json
{
  "total_open": 2,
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

- **Code Mode에서 반환값 파싱**: MCP 서버가 `content: [{ type: "text", text: "<JSON>" }]`를 반환할 때, `execute` 런타임은 단일 텍스트 응답을 문자열(또는 객체)로 넘겨줍니다. 서버가 기계 판독 가능한 구조화 JSON을 출력하도록 설계하면 JS 안에서 `JSON.parse()`로 안정적으로 조인·필터링할 수 있습니다.
- **옵션 주입은 `shell=False`여도 발생한다**: `subprocess.run(["python3", "checker.py", user_input])`처럼 셸을 거치지 않아도 `user_input`이 `-`로 시작하면 하위 CLI가 플래그로 해석합니다. 반드시 ① `-` 시작 값 거부 ② CLI 인자 앞 `--` 구분자 배치를 함께 적용하세요.
- **SQLite 읽기 전용 연결과 `Path.as_uri()`**: `f"file:{path}?mode=ro"` 대신 `f"{path.resolve().as_uri()}?mode=ro"`를 써야 공백·한글 경로와 Windows 드라이브 경로(`C:\...`)에서도 깨지지 않습니다.
- **오류 메시지도 모델의 설명서**: v2 Code Mode는 `inputSchema`의 `enum`을 서버 호출 전에 먼저 검증해 `Expected "payment" | "auth" | "gateway" | "billing"` 안내를 돌려주고, 스키마를 통과한 도메인 오류(예: 없는 티켓 `#9999`)는 서버가 `isError: true`로 `"search_tickets로 번호를 먼저 확인하세요"` 같은 다음 행동 힌트를 반환합니다.
