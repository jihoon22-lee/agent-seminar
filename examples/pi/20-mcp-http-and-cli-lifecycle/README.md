# PI-20: Streamable HTTP MCP 서버, CLI 수명주기(`pi mcp add/list/remove`), Bearer 인증 및 재시작 복구

- **난이도**: ★★★ · **모델**: 불필요 (`check.py` 가짜 LLM 검증) · **기준**: `pi 1.11.0`

## 목적

원격 또는 사내 HTTP 기반 MCP 서버를 `pi`에 연결하고 운영할 때 필요한 전체 수명주기를 로컬 Python Streamable HTTP 서버로 재현·검증합니다.

1. **CLI 수명주기**: `pi mcp add <name> -l --url ... --bearer-token-env-var ...`, `pi mcp list --json`, `pi mcp remove <name> -l`로 `.pi/mcp.json`을 선언적으로 관리합니다.
2. **프로젝트 신뢰 경계(`trust.json`)**: `pi mcp list`가 미신뢰 프로젝트의 `.pi/mcp.json`을 자동 무시하고 안내(`note`)를 출력하는 보안 동작을 확인합니다.
3. **Bearer 토큰 인증**: 환경변수 미설정 및 오입력 토큰에 대해 HTTP `401 Unauthorized` 거부 → `pi mcp list --json` 종료 코드 `1` 보고, 유효 토큰 시 정상 연결(`state: "connected"`)을 확인합니다.
4. **MCP 리소스 조회**: `list_mcp_resources` 및 `read_mcp_resource`로 런북 마크다운과 SLO JSON 리소스를 읽어 옵니다.
5. **서버 재시작 복구(Reconnect Resilience)**: 세션 실행 도중 HTTP 서버가 실제로 재기동(`boot_id: 1 → 2`, 기존 `Mcp-Session-Id` 만료 → HTTP `404`)되어도 `pi`가 자동으로 세션을 재초기화(`initialize`)하고 다음 호출을 이어가는 동작을 검증합니다.

## 핵심 개념 (`pi 1.11.0` Streamable HTTP MCP)

| 항목 | 동작 |
|---|---|
| 전송 프로토콜 | Streamable HTTP (`POST /mcp`, `DELETE /mcp`, `Mcp-Session-Id` 헤더). 레거시 SSE(`type: "sse"`)는 거부됨 |
| 인증 헤더 설정 | `--bearer-token-env-var OPS_MCP_TOKEN` → `"headers": { "Authorization": "Bearer ${OPS_MCP_TOKEN}" }` 저장 |
| `pi mcp list --json` 종료 코드 | 활성 서버 중 하나라도 미연결·오류이면 `exit 1`, 모두 정상이면 `exit 0` |
| `pi mcp list` 프로젝트 신뢰 | `settings.json`의 `defaultProjectTrust`와 별개로, 저장된 `trust.json`에 등록된 프로젝트의 `.pi/mcp.json`만 읽음 |
| 리소스 도구 자동 추가 | 연결된 서버가 `capabilities.resources`를 광고하면 `list_mcp_resources`, `list_mcp_resource_templates`, `read_mcp_resource`가 자동 등록됨 |
| 세션 만료 복구 | 재시작 후 기존 `Mcp-Session-Id`에 서버가 HTTP `404`를 반환하면 `pi`가 투명하게 새 `initialize`를 수행하고 요청을 재실행 |

## 파일 구성

```text
20-mcp-http-and-cli-lifecycle/
├── README.md
├── http_mcp_server.py   # 순수 표준 라이브러리 Streamable HTTP MCP 서버 (Bearer 인증, 리소스, boot_id/재시작)
└── check.py             # 12개 항목 자동 검증 (임시 샌드박스 프로젝트 사용, 레포 오염 없음)
```

## 실행 방법

### 1. 자동 검증 실행 (`pi 1.11.0` + `FakeLLM`)

```bash
python3 examples/pi/20-mcp-http-and-cli-lifecycle/check.py
```

### 2. 수동 체험 (로컬 HTTP MCP 서버 띄우기 + CLI 명령 확인)

```bash
# 터미널 1: 로컬 Streamable HTTP MCP 서버 기동
python3 examples/pi/20-mcp-http-and-cli-lifecycle/http_mcp_server.py \
  --port 8765 --token demo-secret

# 터미널 2: 임시 프로젝트에 서버 등록·점검·제거
mkdir -p /tmp/pi20-demo && cd /tmp/pi20-demo
pi mcp add ops -l \
  --url http://127.0.0.1:8765/mcp \
  --bearer-token-env-var OPS_MCP_TOKEN \
  --exposure codemode \
  --description "Ops telemetry and runbooks"

# 프로젝트 신뢰 승인 후 상태 점검
OPS_MCP_TOKEN=demo-secret pi mcp list --json
pi mcp remove ops -l
```

## 기대 결과

- `pi mcp add ops -l ...` 실행 시 `.pi/mcp.json`에 `url`, `headers.Authorization = "Bearer ${OPS_MCP_TOKEN}"`, `exposure: "codemode"`가 기록됩니다.
- `OPS_MCP_TOKEN`이 누락되거나 잘못된 값이면 `pi mcp list --json`이 `exit 1`과 `state: "failed"`를 반환합니다.
- 유효한 토큰으로 연결된 세션에서 1차 턴 `server_status`는 `boot_id: 1`(`session_id: "boot1-..."`)을 반환합니다.
- 1차 턴 직후 서버 소켓이 재기동(`boot_id: 2`, 기존 세션 만료 → HTTP `404`)되어도 2차 턴에서 `pi`가 자동 재초기화 후 `boot_id: 2`(`session_id: "boot2-..."`)와 `ops://runbooks/payment-timeout`, `ops://config/slo.json` 리소스를 정상 수신합니다.
- `pi mcp remove ops -l` 후 `.pi/mcp.json`과 `pi mcp list --json`에서 서버가 제거됩니다.

## 실전 함정 및 주의사항

- **`pi mcp list`와 프로젝트 신뢰(`trust.json`)**: 세션 실행에서는 `--approve` 또는 `settings.json`의 `defaultProjectTrust: "always"`로 프로젝트 리소스를 승인할 수 있지만, 세션 밖에서 실행되는 `pi mcp list` CLI는 `trust.json`에 저장된 신뢰 경로만 읽습니다. 미신뢰 상태에서는 `"note": ".../.pi/mcp.json is ignored because the project is not trusted."`가 출력됩니다.
- **토큰 하드코딩 금지**: `--header "Authorization=Bearer raw-secret"` 대신 `--bearer-token-env-var OPS_MCP_TOKEN`을 사용하면 `.pi/mcp.json`에 평문 시크릿 대신 `"Bearer ${OPS_MCP_TOKEN}"` 참조만 저장되어 Git 저장소 유출을 방지할 수 있습니다.
- **재시작 시 `Mcp-Session-Id` 404 규약**: Streamable HTTP MCP 서버를 무상태(stateless)가 아닌 세션 기반으로 구현했다면, 서버 재기동 후 알 수 없는 `Mcp-Session-Id` 요청에 HTTP `404`를 반환해야 클라이언트가 즉시 재초기화(reconnect) 경로를 탑니다.
