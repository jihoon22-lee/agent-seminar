# V2-25: MCP 실전 장애 갤러리와 Code Mode 오류 복구

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: `opencode v2.6.7` · **v1 대응**: M9(`m9-pitfalls`)

## 목적

로컬 stdio MCP 서버가 연결되지 않거나 도구 실행 중 실패할 때 가장 흔히 만나는 장애 패턴을 재현하고,
`opencode v2.6.7`에서 원인을 빠르게 진단·복구하는 실전 절차를 검증합니다.

1. **stdout 오염 vs stderr 분리**: 디버그 배너를 `stdout`에 출력하면 JSON-RPC 프레이밍이 깨져 타임아웃 실패하지만, `stderr`로 분리하면 정상 연결됩니다.
2. **필수 `{env:REQUIRED_API_KEY}` 누락 진단**: 환경변수 없이 종료 코드 2로 빠져나간 서버를 `opencode mcp list`로 확인하고, 키 주입 후 복구되는 과정을 검증합니다.
3. **Code Mode `<tool-repair>` vs 진짜 런타임 예외 vs MCP `isError`**: v1 습관의 직접 호출은 자동 복구되고, `execute` 내부 JS 예외나 MCP `isError: true`는 세션을 깨지 않고 모델에게 깔끔하게 전달됩니다.

## v1 대비 변화와 핵심 개념

| 항목 | opencode v1 (M9) | opencode v2 (`v2.6.7`) |
|---|---|---|
| MCP 설정 위치 | `mcp.<name>` | `mcp.servers.<name>` (`timeout`은 `startup`/`catalog`/`execution`으로 자동 정규화) |
| 도구 호출 방식 | 개별 도구(`clean_srv_lookup_status`) 직접 노출 | 기본 **Code Mode(`execute`)** — 직접 호출해도 `<tool-repair>`로 자동 우회 |
| `opencode mcp list` 동작 | 실행 시점에 즉시 모든 서버에 연결 시도 | **지연 연결(lazy-connect)** 구조: 공유 서비스(또는 `opencode serve`)에서 세션이 초기화된 뒤 `mcp list`가 실시간 상태(`✓`/`✗`/`○`)를 보고 |
| `serve` 접속 인증 | 로컬 포트 무인증 | `opencode serve` 원격/로컬 접속 시 `OPENCODE_PASSWORD` 인증 요구 |

### 왜 `execute` 오류와 MCP `isError`를 구분해야 하나?

- **직접 호출 실수(`clean_srv_lookup_status`)**: v2가 `<tool-repair>` 블록과 함께 내부적으로 `tools.clean_srv.lookup_status(input)`을 대신 실행해 주고 다음 호출법을 알려 줍니다.
- **JS 런타임 오류(`null.missingProp`)**: Code Mode 샌드박스 내부에서 `TypeError: ... at <program>:1:24`로 포착되어 모델에게 그대로 반환되며, MCP 서버 연결이나 세션은 유지됩니다.
- **MCP 소프트 오류(`isError: true`)**: 서버가 예외를 잡아 `isError: true`로 응답하면 프로세스가 죽지 않으므로, 모델이 오류 메시지를 읽고 다음 턴에 같은 서버의 다른 도구를 계속 호출할 수 있습니다.

## 파일 구성

```text
25-mcp-pitfalls-and-recovery/
├── README.md          # 이 문서
├── opencode.jsonc     # broken_stdout, needs_env({env:REQUIRED_API_KEY}), clean_srv 등록
├── broken_stdout.py   # 고장 1: stdout에 줄바꿈 없는 배너를 출력해 JSON-RPC 파싱 실패 유도
├── needs_env.py       # 고장 2: REQUIRED_API_KEY 누락 시 stderr 기록 후 exit(2) 종료
├── clean_stderr.py    # 정상 서버: stderr 전용 로깅, UTF-8 고정, isError 소프트 오류 처리
└── check.py           # 자동 검증 스크립트 (11개 항목, 모델 불필요)
```

## 실행 방법

```bash
cd examples/opencode-v2/25-mcp-pitfalls-and-recovery
python3 check.py
```

### 손으로 직접 진단해 보기

```bash
# 1) 서버를 직접 띄워 첫 줄이 순수 JSON-RPC인지 확인 (가장 빠른 stdout 오염 진단)
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"cli","version":"1"}}}\n' | python3 broken_stdout.py
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"cli","version":"1"}}}\n' | python3 clean_stderr.py

# 2) 프로젝트 설정 정규화 확인
opencode --standalone debug config

# 3) 서비스(또는 opencode serve)에서 세션 실행 후 MCP 상태 진단
opencode mcp list
```

## 기대 결과

`REQUIRED_API_KEY`가 비어 있을 때 워밍업된 서버에서 `opencode mcp list` 출력:

```text
✗ broken_stdout  failed: Request timed out
✓ clean_srv      connected
✗ needs_env      failed: Connection closed: MCP server process exited with code 2: missing REQUIRED_API_KEY
```

`REQUIRED_API_KEY`를 설정하고 재실행하면 `needs_env`가 `✓ connected`로 바뀌며, `python3 check.py` 결과는 다음과 같습니다:

```text
[PASS] 직접 프로브: broken_stdout.py 첫 줄은 배너가 섞여 유효한 JSON이 아님
[PASS] 직접 프로브: clean_stderr.py는 stdout에 순수 JSON-RPC만, 배너 로그는 stderr로 분리 출력
[PASS] debug config에 broken_stdout, needs_env, clean_srv 3개 서버가 모두 등록됨
[PASS] 새 --standalone 인스턴스 직후 mcp list는 지연 초기화 특성으로 서버가 아직 기동 전임을 표시
[PASS] opencode mcp list 진단(키 누락): broken_stdout 타임아웃 실패, needs_env exit 2 실패, clean_srv 연결 성공
[PASS] REQUIRED_API_KEY 설정 후 mcp list에서 needs_env가 connected로 복구되고 verify_key 호출 성공
[PASS] Code Mode 복합 시나리오 실행이 크래시 없이 정상 종료됨
[PASS] Code Mode 정상 execute 호출로 billing 상태 수신
[PASS] v1 방식 직접 호출(clean_srv_lookup_status) 시 v2가 <tool-repair>로 자동 복구해 auth 상태 반환
[PASS] execute 내부 순수 JS 런타임 예외(TypeError)가 세션을 깨지 않고 모델에게 깔끔하게 반환됨
[PASS] MCP isError=true(fail_soft) 반환 후에도 서버가 생존해 후속 lookup_status(search) 호출 성공
== 11 checks, 0 failed, 0 warnings
```

## 실전 함정과 주의사항

1. **`opencode mcp list --standalone`이 `No MCP servers configured`를 출력하는 이유**:
   v2.6.7은 프로젝트 MCP 서버를 첫 세션 턴에서 지연 연결(lazy-connect)합니다. 빈 `--standalone` 프로세스에 곧바로 `mcp list`를 물으면 아직 연결된 서버가 없어 비어 있는 것처럼 보입니다. 실제 상태를 보려면 공유 서비스가 실행 중이거나(`opencode service status`), 세션 1회 실행 후 `opencode mcp list --server <url>`(또는 플러그인 내부 `ctx.mcp.list()`)로 확인하세요.
2. **배너 출력의 함정 — "줄바꿈 있는 `print()`는 우연히 통과할 수 있다"**:
   줄바꿈이 없는 출력(`sys.stdout.write("starting... ")`)은 뒤따르는 JSON 응답 줄을 통째로 망가뜨려 `Request timed out`을 유발합니다. 다른 MCP 클라이언트와의 호환성을 위해 **모든 로그·경고는 예외 없이 `sys.stderr`로** 보내야 합니다.
3. **고장 서버와 정상 서버가 같은 `opencode.jsonc`에 있을 때의 초기 대기**:
   `broken_stdout`처럼 타임아웃까지 버티는 서버가 섞여 있으면 첫 턴의 연결 Settling 시간이 길어질 수 있습니다. 로컬 서버에는 적절한 `timeout`(ms)을 두고, 사용하지 않는 고장 서버는 `"enabled": false`로 꺼 두세요.
4. **비밀값 `{env:NAME}`을 하드코딩하지 않기**:
   `opencode.jsonc`에는 항상 `"{env:REQUIRED_API_KEY}"` 자리표시자만 두고, 서버 코드에서는 빈 문자열일 때 명확한 오류를 `stderr`에 남기고 종료하도록 작성하면 팀원 온보딩 시 원인 파악이 빨라집니다.
