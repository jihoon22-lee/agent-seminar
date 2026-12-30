# 0. OpenCode v1 → v2 마이그레이션 가이드

모든 내용은 **opencode v2.6.7**에서 직접 실행해 확인했습니다.

## 아키텍처의 근본적 변화

OpenCode v1은 실행할 때마다 개별 프로세스가 뜨는 단발 도구였습니다. OpenCode v2는 **사용자 계정당 하나의 공유 백그라운드 서비스(`opencode service` / `opencode serve`)**를 중심으로 재설계되었습니다.

- **멀티 클라이언트**: 터미널 TUI, `opencode run`, 데스크톱 앱, 브라우저(`opencode pair`), 원격 머신(`opencode machine`), IDE(`opencode acp`), REST 호출(`opencode api`)이 모두 같은 서버를 공유합니다.
- **실시간 핫리로드(Live Hot-Reload)**: 서버가 설정 파일, `.opencode/skills/`, `.opencode/plugins/`를 감시(inotify)해 세션을 끊지 않고 다음 턴에 바로 반영합니다.
- **도구 이름과 주요 인자 변경**: v1의 `bash` 도구가 **`shell`**로, `task` 도구가 **`subagent`**로 바뀌었으며, `read`/`write`/`edit` 인자도 `filePath` → **`path`**로, `skill` 인자는 `name` → **`id`**로 간결해졌습니다.
- **MCP Code Mode 기본화**: MCP 서버 도구를 매 턴마다 개별 스키마로 전부 나열하지 않고 **`execute`** 도구를 통해 JS 코드(`tools.<서버>.<도구>(args)`)로 조합·호출합니다. 모델이 예전처럼 `서버_도구` 이름으로 직접 불러도 `<tool-repair>`가 자동으로 실행하고 교정합니다.

## 그대로 되는 것 vs 바뀌는 것

| 영역 | v1 (`1.19.5`) | v2 (`2.6.7`) | 마이그레이션 난이도 |
|---|---|---|---|
| 스킬 (`.opencode/skills/*/SKILL.md`) | 동작 | 그대로 동작 + `.agents/skills/` 공용 지원 + 핫리로드 | 변경 없음 |
| 설정 파일 | `opencode.json` | `opencode.json` / `opencode.jsonc` (주석 지원), TUI 설정은 `cli.json`으로 분리 | 낮음 |
| 권한 (`permission`) | `"permission": { "bash": { "*": "ask" } }` | `"permissions": [{ "action": "shell", "resource": "*", "effect": "ask" }]` (v1 형식도 자동 변환됨) | 낮음 |
| MCP (`mcp`) | `"mcp": { "glossary": { ... } }` | `"mcp": { "servers": { "glossary": { ... } } }` (v1 형식도 자동 변환됨) | 낮음 |
| **플러그인 API** | `@opencode-ai/plugin` 함수 export (객체 반환) | **`@opencode/plugin` 내장 + `Plugin.define({ id, setup(ctx) })`** (v1 코드 **비호환**) | **재작성 필요** |
| **플러그인 설정 키** | `"plugin": [...]` | `"plugins": ["pkg", { "package": "...", "options": {...} }]` | **수정 필요** |
| SDK 클라이언트 | `@opencode-ai/sdk` | `@opencode/client` | 재작성 필요 |

## 3단계 마이그레이션 체크리스트

1. **설정 정규화 확인**: 프로젝트 폴더에서 `opencode --standalone debug config`를 실행해 v1 설정이 `permissions`(배열)와 `mcp.servers`로 의도대로 읽히는지 확인합니다. ([V2-01 예제](../../../examples/opencode-v2/01-migration-v1-to-v2/))
2. **도구명 점검**: 규칙·프롬프트·권한 정책에서 `bash`를 `shell`로, `task`를 `subagent`로 정리합니다.
3. **플러그인 포팅**: `.opencode/plugins/`의 각 파일을 `export default Plugin.define({ id, async setup(ctx) { ... } })`로 옮기고 `ctx.tool.hook`, `ctx.shell.hook`, `ctx.permission.hook`으로 전환합니다. ([V2-07 예제](../../../examples/opencode-v2/07-plugin-define-guard/))
