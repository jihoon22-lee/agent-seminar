# opencode v2 예제 목록 (`v2.6.7`)

OpenCode v2의 핵심 변화(공유 서비스·`--standalone`, `--worktree`, `{ action, resource, effect }` 정책, Code Mode MCP, `Plugin.define`, 커스텀 도구·출력 마스킹·커스텀 에이전트)를 실제 `opencode v2.6.7` 바이너리로 자동 검증하는 예제 14개입니다.

모든 예제는 `python3 tools/run_checks.py opencode-v2`로 모델 한도 없이 결정적으로 검증할 수 있습니다.
가이드: [docs/opencode-v2/guide/](../../docs/opencode-v2/guide/) · 발표 메모: [presenter-notes.md](../../docs/opencode-v2/presenter-notes.md)

| ID | 폴더 | 무엇을 보여 주나 | 난이도 | 가이드 |
|---|---|---|---|---|
| V2-01 | [01-migration-v1-to-v2](01-migration-v1-to-v2/) | v1(`permission.bash`, `mcp.<name>`) vs v2(`permissions`, `mcp.servers`, JSONC) 자동 정규화 비교 | ★☆☆ | [0. 마이그레이션](../../docs/opencode-v2/guide/00-v1-to-v2-migration.md) |
| V2-02 | [02-config-layers-policy](02-config-layers-policy/) | 설정 계층(`debug config`), `debug agents`, `effect: "deny"` 정책 강제 | ★★☆ | [1. 서비스·설정](../../docs/opencode-v2/guide/01-service-and-config.md) |
| V2-03 | [03-standalone-worktree](03-standalone-worktree/) | `--standalone` 격리 + `--worktree --archived --format json` 병렬 작업 공간 | ★☆☆ | [1. 서비스·설정](../../docs/opencode-v2/guide/01-service-and-config.md) |
| V2-04 | [04-skills-hotreload](04-skills-hotreload/) | `.opencode/skills/` + `.agents/skills/` 점진적 공개와 `skill` 도구 로드 | ★☆☆ | [2. 스킬](../../docs/opencode-v2/guide/02-skills.md) |
| V2-05 | [05-mcp-local-codemode](05-mcp-local-codemode/) | `mcp.servers` 로컬 stdio 서버의 Code Mode(`execute`) 호출과 `<tool-repair>` | ★★☆ | [3. MCP](../../docs/opencode-v2/guide/03-mcp.md) |
| V2-06 | [06-mcp-remote-reconnect](06-mcp-remote-reconnect/) | 원격 Streamable HTTP MCP, `{env:}` Bearer 인증, 서버 재시작 후 자동 재연결 | ★★☆ | [3. MCP](../../docs/opencode-v2/guide/03-mcp.md) |
| V2-07 | [07-plugin-define-guard](07-plugin-define-guard/) | `Plugin.define` + `ctx.tool.hook("execute.before")`로 `.env` 접근 및 셸 우회 차단 | ★★☆ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| V2-08 | [08-plugin-audit-shell](08-plugin-audit-shell/) | `ctx.tool.hook("execute.after")` 감사 로그, `ctx.shell.hook` 환경 주입, `ctx.storage` | ★★☆ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| V2-09 | [09-plugin-policy-events](09-plugin-policy-events/) | `ctx.permission.hook("evaluate")` 동적 `deny` 격상과 `ctx.event.subscribe` | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| V2-10 | [10-combined-team-platform](10-combined-team-platform/) | Policy + Skill + Code Mode MCP + v2 Plugin이 협력하는 장애 분석 종합 예제 | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| V2-11 | [11-plugin-custom-tool](11-plugin-custom-tool/) | `ctx.tool.transform` `reg.add()`로 커스텀 도구(`team_oncall`) + 출력 스키마 등록 | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| V2-12 | [12-plugin-output-redaction](12-plugin-output-redaction/) | `execute.after`에서 `ev.result.content[].text` 시크릿(API 키·JWT) 자동 마스킹 | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| V2-13 | [13-custom-agents-and-commands](13-custom-agents-and-commands/) | 마크다운 커스텀 에이전트(`.opencode/agents/reviewer.md`) 읽기 전용 강제 & `/triage` | ★★☆ | [1. 서비스·설정](../../docs/opencode-v2/guide/01-service-and-config.md) |
| V2-14 | [14-plugin-dynamic-transform](14-plugin-dynamic-transform/) | `ctx.tool.transform` `reg.update()` 내장 도구 설명 보강 & `ctx.skill`/`agent` 인트로스펙션 | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
