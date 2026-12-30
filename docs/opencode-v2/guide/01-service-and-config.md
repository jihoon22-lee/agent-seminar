# 1. 공유 백그라운드 서비스, 설정 계층과 정책

기준 버전: **opencode v2.6.7** · 관련 예제: [V2-02](../../../examples/opencode-v2/02-config-layers-policy/), [V2-03](../../../examples/opencode-v2/03-standalone-worktree/)

## 공유 서비스 vs `--standalone`

| 실행 방식 | 언제 쓰나 | 주요 명령 |
|---|---|---|
| **백그라운드 서비스** (기본) | 일상 개발. 여러 터미널·웹·앱에서 세션과 MCP 연결 공유 | `opencode service start/status/restart/stop` |
| **`--standalone`** | CI, 자동화 테스트(`check.py`), 격리된 실험 | `opencode run --standalone ...` |
| **`--server <URL>`** | 원격·공용 `opencode serve` 인스턴스에 연결 | `opencode --server http://...` |

추가 멀티 클라이언트 기능:
- `opencode pair`: 브라우저나 앱을 현재 서비스에 연결하는 일회용 페어링 링크 발급
- `opencode machine add/list/remove/update`: 원격 머신 워커 관리
- `opencode acp`: 에디터/IDE 연동용 Agent Client Protocol 서버
- `opencode reload`: 설정·스킬·에이전트 즉시 리로드

## Git Worktree 병렬 격리 (`--worktree`)

`opencode run --worktree [이름]`은 현재 저장소에서 detached HEAD worktree를 자동으로 만들어 세션을 실행합니다. 메인 작업 트리를 건드리지 않고 여러 실험이나 에이전트 작업을 병렬로 돌릴 수 있습니다.

```bash
opencode run --standalone --worktree feature-exp --archived --format json "리팩터링 초안 작성"
```

- `--archived`: CI/스크립트 실행이 평소 세션 목록을 어지럽히지 않도록 아카이브 상태로 기록
- `--format json`: `step_start`, `tool_use`, `text`, `step_finish` JSONL 스트림 출력

## 설정 4계층과 `cli.json`

v2의 `opencode --standalone debug config`는 병합된 단일 JSON 대신 **설정 소스 배열(`directory` / `document`)**을 출력해 어느 파일에서 어떤 설정이 왔는지 바로 추적할 수 있습니다.

1. **Managed (시스템/사내 정책)**: `/etc/opencode/opencode.json` (최우선 — 사용자·프로젝트가 덮어쓸 수 없음)
2. **전역 사용자**: `~/.config/opencode/opencode.jsonc` (터미널 UI 설정은 `~/.config/opencode/cli.json`으로 분리)
3. **프로젝트**: `<프로젝트>/opencode.jsonc`, `.opencode/opencode.jsonc`
4. **런타임 오버레이**: `OPENCODE_CONFIG`, `OPENCODE_CONFIG_CONTENT`

## `{ action, resource, effect }` 정책 모델

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "permissions": [
    { "action": "shell", "resource": "*", "effect": "allow" },
    { "action": "shell", "resource": "git push*", "effect": "deny" },
    { "action": "read", "resource": "*.secret", "effect": "deny" },
    { "action": "experimental.server.pair", "resource": "*", "effect": "deny" }
  ]
}
```

- **마지막 일치가 이긴다(last-match-wins)**.
- `opencode --standalone debug agents`로 `build` 등 에이전트별 최종 적용 권한을 확인할 수 있습니다(기본 `build`에는 `read *.env = ask`, `*.env.example = allow`, `browser = deny` 포함).
- v2에서는 `external_directory` 접근이 기본 허용되므로, worktree나 사내 보안 환경에서는 명시적 `deny` 규칙과 플러그인 가드를 함께 설계하는 것이 안전합니다.
