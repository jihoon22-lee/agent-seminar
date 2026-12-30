# 5. 헤드리스 자동화(JSON/RPC/SDK) 및 문제 해결

기준 버전: **pi 1.11.0** · 관련 예제: [PI-10](../../../examples/pi/10-rpc-and-combined/)

## 자동화 인터페이스 선택

- **`pi -p --mode json`**: CI·단발 스크립트. stdout으로 JSONL 이벤트 스트림 출력.
- **`pi --mode rpc`**: 외부 앱·에디터·오케스트레이터에서 장시간 세션을 양방향 JSONL로 제어 (`get_state`, `get_commands`, `prompt`, `steer`, `abort` 등).
- **HTML 내보내기**: `pi --export session.jsonl report.html`로 세션을 공유 가능한 단일 HTML로 변환.

## OpenCode에서 Pi로 MCP 옮기기

| 항목 | OpenCode v2 (`opencode.jsonc`) | Pi (`mcp.json`) |
|---|---|---|
| 최상위 키 | `"mcp": { "servers": { ... } }` | `"mcpServers": { ... }` |
| 로컬 명령 | `"command": ["python3", "srv.py"]` | `"command": "python3", "args": ["srv.py"]` |
| 환경 변수 키 | `"environment"` + `{env:NAME}` | `"env"` + `${NAME}` (또는 `!command`) |
| 원격 서버 | `"type": "remote", "url": "..."` | `"url": "..."` (type 생략 가능) |

## 자주 만나는 증상별 진단표

| 증상 | 원인 | 해결 |
|---|---|---|
| `-p` 모드에서 `.pi/settings.json`·확장이 안 읽힘 | 비대화형 모드에서 Project Trust 미승인 | `--approve` 명시 (또는 전역 `defaultProjectTrust: "always"`) |
| `pi --agent-dir ... mcp list --json` 오류 | 서브커맨드(`mcp`, `install`, `config`)는 최상위 플래그가 뒤에 올 수 없음 | 환경 변수 `PI_CODING_AGENT_DIR=... pi mcp list --json` 사용 |
| `pi mcp list --json`에서 프로젝트 `.pi/mcp.json`이 무시됨 | 프로젝트가 `trust.json`에 아직 신뢰 등록되지 않음 | 프로젝트에서 대화형 `pi`로 신뢰(`/trust`)하거나 전역 `mcp.json` 확인 |
| `codemode` 도구 호출 시 검증 실패 | 파라미터 이름이 `script`가 아니라 **`code`** | `{ "code": "return await tools..." }` 사용 |
| 패키지 설치 후 타입/인스턴스 충돌 경고 | `@earendil-works/pi-*`를 `dependencies`에 넣음 | `peerDependencies: "*"`로 이동 |
