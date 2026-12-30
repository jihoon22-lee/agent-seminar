# 5. OpenCode v2 문제 해결 및 확인 명령

기준 버전: **opencode v2.6.7**

## 자주 만나는 증상별 진단표

| 증상 | 원인 | 확인과 해결 |
|---|---|---|
| v1에서 쓰던 `.opencode/plugins/*.js`가 로드되지 않음 | v1 함수 export는 v2에서 `PluginModule.LoadError`로 거부됨 | `export default Plugin.define({ id, async setup(ctx) { ... } })`로 포팅 (`--print-logs --log-level debug`로 확인) |
| `bash` 도구를 차단했는데 셸 명령이 그대로 실행됨 | v2에서 도구 이름이 `bash` → `shell`로 변경됨 | `event.tool === "shell"` 및 `permissions`의 `action: "shell"` 사용 |
| `opencode debug paths --standalone` 오류 | `debug paths`는 로컬 명령이라 `--standalone` 플래그가 없음 | `opencode debug paths`는 `--standalone` 없이 실행 |
| `--log-level DEBUG` 오류 | v2 CLI는 소문자 레벨만 허용 (`all\|trace\|debug\|info\|warn\|error`) | `--log-level debug`로 소문자 지정 |
| 모델의 도구 목록에 MCP 도구가 안 보임 | v2 기본값이 **Code Mode(`execute`)**여서 개별 도구 대신 `execute`로 묶임 | `execute` 안에서 `await tools.<서버>.<도구>(args)` 호출 (직접 호출해도 `<tool-repair>` 동작) |
| 테스트 실행 시 개인 백그라운드 서비스 설정이 섞임 | 기본 모드가 공유 백그라운드 데몬에 접속함 | 테스트·CI에서는 반드시 `--standalone`과 격리된 `XDG_*` 경로 사용 |
| `opencode mcp list`가 프로젝트 `opencode.jsonc`를 안 보여 줌 | `mcp list`는 전역 설정 중심으로 조회하는 경우가 있음 | 프로젝트 연결 검증은 `opencode --standalone debug config`와 `run`으로 확인 |

## 모델 없이 확인하는 핵심 명령

```bash
opencode --version                        # 버전 확인 (v2.6.7)
opencode debug paths                      # data/config/cache/state/log 경로 확인
opencode --standalone debug config        # 설정 파일 계층과 정규화 결과(JSON 배열)
opencode --standalone debug agents        # 에이전트별 최종 권한 규칙(JSON 배열)
opencode service status                   # 공유 백그라운드 서버 상태
opencode plugin list --standalone --builtin
opencode run --standalone --print-logs --log-level debug ...
```
