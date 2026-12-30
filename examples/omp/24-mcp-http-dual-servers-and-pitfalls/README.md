# OMP-24: 고급 `.omp/mcp.json` — 이중 stdio(SQLite RO + 안전 CLI 래퍼), Bearer 인증 Streamable HTTP MCP, 거버넌스 및 장애 격리

- **난이도**: ★★★ · **모델**: 불필요(자동 검증은 `OmpSandbox` + `FakeLLM` + 로컬 HTTP/stdio 서버) · **기준**: omp/19.8.11

## 무엇을 보여 주나

실무 MCP 운영에서는 단일 데모 서버를 넘어 **복수 stdio 서버 + 인증이 필요한 원격 Streamable HTTP 서버 + 거버넌스 차단 + 고장난 서버 격리**를 한꺼번에 다뤄야 합니다.

이 예제는 Python 표준 라이브러리만으로 5가지 프로덕션 MCP 패턴을 OMP `19.8.11`에서 완전히 검증합니다.

1. **이중 stdio MCP 서버 (`.omp/mcp.json`)**:
   - `tickets` (`tickets_mcp.py`): `sqlite3.connect("file:...?mode=ro", uri=True)` + `PRAGMA query_only = ON` 이중 잠금으로 `DELETE`/DDL 쓰기를 원천 차단하는 읽기 전용 장애 티켓 DB 서버 (테스트 DB는 반드시 임시 샌드박스 `sb.root`에만 생성)
   - `lintcli` (`lint_cli_mcp.py`): `shell=False` 고정 + `--` 옵션 구분자 + 입력 검증으로 `--플래그` 옵션 주입, `../`·절대 경로 탈출, `;|&$><` 셸 메타문자 주입을 모두 `isError: true`로 거부하는 안전 CLI 래퍼
2. **Bearer 인증 Streamable HTTP MCP 서버 (`http_auth_mcp.py`)**:
   - `.omp/mcp.json`의 `"type": "http"`, `"url"`, `"headers": {"Authorization": "Bearer ..."}` 구성으로 인증 헤더 전송 및 정상 호출 검증
   - 잘못된 토큰(`401 Unauthorized`) 시 HTTP 서버만 거부되고 형제 stdio 서버는 영향 없이 계속 동작
3. **OMP MCP 거버넌스 3종**:
   - `--only-mcp <name>`: 세션 단위 단일 서버 격리
   - `mcp.allowedServers: [...]`: 허용 목록 외 서버 자동 차단
   - `mcp.enableProjectConfig: false`: 신뢰되지 않은 저장소의 `.omp/mcp.json` 전체 무시
4. **장애 격리(Fault Isolation) & `isError: true` 복구**:
   - 줄바꿈 없는 로그를 `stdout` 응답 앞에 붙여 JSON-RPC 메시지를 깨뜨리는 서버(`stdout-corrupt`)와 즉시 비정상 종료하는 서버(`crash`)가 공존해도 세션이 죽지 않고 정상 서버 3종이 모두 동작
   - 존재하지 않는 티켓(`#9999`), 경로 탈출(`../check.py`), 없는 런북 조회 시 `isError: true` 복구 힌트를 반환하고, 모델이 다음 턴에 정상 인자로 즉시 복구
5. **OMP 고유 `tools.commands` 노출 모드 대조**:
   - 기본값 `tools.commands: true`에서는 MCP 도구를 OpenAI `tools` JSON 스키마 배열 대신 시스템 프롬프트의 경량 명령 카탈로그로 마운트하여 토큰을 절약하며, `tools.commands: false`로 전환하면 모든 `mcp__<server>_<tool>` 스키마를 최상위 도구로 노출

## 파일 구성

```text
24-mcp-http-dual-servers-and-pitfalls/
├── README.md                              이 문서
├── check.py                               보안·RO 잠금·HTTP Bearer·거버넌스·장애 격리·복구 11항목 검증
├── .omp/mcp.json                          이중 stdio 프로젝트 MCP 설정 (tickets + lintcli)
├── seed_db.py                             결정적 장애 티켓 6건 SQLite 시더 (임시 경로 전용)
├── tickets_mcp.py                         읽기 전용 SQLite stdio MCP 서버 (?mode=ro + query_only)
├── mini_linter.py                         결정적 미니 정적 분석 CLI
├── lint_cli_mcp.py                        shell=False 안전 CLI 래퍼 stdio MCP 서버
├── http_auth_mcp.py                       Bearer 인증 로컬 Streamable HTTP MCP 서버 (stdlib)
├── broken_mcp.py                          장애 격리 검증용 고장난 stdio 서버 (stdout-corrupt / crash)
└── sample_workspace/services/
    ├── payment.py                         NO-TIMEOUT, BARE-EXCEPT 결함 샘플
    ├── billing.py                         SELECT-STAR, TODO-FIXME 결함 샘플
    └── gateway.py                         결함 0건 정상 샘플
```

## Streamable HTTP `.omp/mcp.json` 형식 (`omp 19.8.11`)

```json
{
  "mcpServers": {
    "runbooks": {
      "type": "http",
      "url": "http://127.0.0.1:8765/mcp",
      "headers": {
        "Authorization": "Bearer demo-bearer-token"
      }
    }
  }
}
```

## 따라 하기

```bash
cd examples/omp/24-mcp-http-dual-servers-and-pitfalls

# 1. 임시 경로에 DB 시딩 (저장소 내부에 .db 파일을 만들지 마세요)
python3 seed_db.py /tmp/omp24-tickets.db

# 2. OMP가 로드한 이중 stdio MCP 도구 확인
TICKETS_DB=/tmp/omp24-tickets.db omp render-system --tool-prompts

# 3. 특정 서버만 격리 실행 (--only-mcp)
TICKETS_DB=/tmp/omp24-tickets.db omp --only-mcp tickets -p "열린 티켓을 조회해줘"

# 4. Streamable HTTP MCP 서버 단독 기동 (선택)
python3 http_auth_mcp.py --port 8765 --token demo-bearer-token

# 5. 전체 11개 항목 자동 검증
python3 check.py
```

## 주의할 점 (`omp 19.8.11` 실무 팁)

1. **도구 명명 규칙**: OMP는 MCP 도구를 `mcp__<server>_<tool>`(서버 앞 이중 언더스코어 `__`, 서버와 도구 사이 단일 언더스코어 `_`) 형태로 등록합니다. 예: `mcp__tickets_get_ticket`, `mcp__runbooks_service_health`.
2. **`mcp.shared: false`와 `mcp.startupTimeoutMs`**: OMP 기본값은 백그라운드 데몬 공유(`mcp.shared: true`)와 초기 대기 `250ms`(`mcp.startupTimeoutMs: 250`)입니다. CI나 격리 테스트에서 임시 포트·임시 DB를 쓰는 로컬 Python MCP 서버는 `mcp.shared: false` 및 `mcp.startupTimeoutMs: 5000`을 지정해야 데몬 캐시 간섭과 콜드 스타트 레이스를 피할 수 있습니다.
3. **절대 `stdout`에 로그를 쓰지 마세요**: `stdout`은 JSON-RPC 메시지 전용입니다. `omp 19.8.11`은 줄바꿈까지 있는 로그 한 줄은 무시하지만, 줄바꿈 없이 출력한 로그(`print(..., end="")`, `sys.stdout.write(...)`)는 다음 응답 앞에 붙어 그 응답을 통째로 못 쓰게 만듭니다. 초기화 응답이 깨지면 서버가 로드되지 않고, 호출 응답이 깨지면 `timeout`까지 기다렸다가 실패합니다. 진단 로그는 모두 `sys.stderr`로 보내세요.
4. **SQLite 읽기 전용은 URI + PRAGMA 이중 잠금**: `file:<path>?mode=ro`만으로도 OS 레벨 쓰기가 막히지만, `PRAGMA query_only = ON`을 함께 걸어 두면 실수로 쓰기 커넥션이 열리더라도 DML/DDL을 한 번 더 차단합니다.
