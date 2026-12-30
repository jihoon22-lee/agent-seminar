# opencode v2 예제 모음 (`v2.6.7`, 총 34개)

OpenCode v2(`v2.6.7`)의 모든 핵심 아키텍처와 실무 패턴 — 공유 백그라운드 서비스·`serve` HTTP API, 5계층 설정 우선순위, `--worktree` 격리, 비동기 `subagent`, 점진적 공개 스킬·`ctx.skill.transform`, **MCP Code Mode (`execute`)**·`resources`/`prompts`·`ctx.mcp.transform`, `Plugin.define`과 26개 `ctx` 네임스페이스, 그리고 4레이어 프로덕션 캡스톤까지 — 을 **실제 `opencode v2.6.7` 바이너리 + `FakeLLM` 샌드박스**로 결정적 자동 검증하는 34개 예제입니다.

- 교과서 가이드: [docs/opencode-v2/guide/](../../docs/opencode-v2/guide/)
- 발표자 매뉴얼: [docs/opencode-v2/presenter-notes.md](../../docs/opencode-v2/presenter-notes.md)

---

## 빠른 실행 (모델 한도 · 인터넷 불필요)

모든 예제는 격리된 `OpenCodeV2Sandbox`(`--standalone` + 임시 `XDG_*` 경로)와 로컬 `FakeLLM`을 사용하므로 개인 설정·세션 DB를 건드리지 않고 100% 결정적으로 검증됩니다.

```bash
# 1) 34개 전체 예제 일괄 검증 (약 2~3분)
python3 tools/run_checks.py opencode-v2

# 2) 특정 예제만 선택 검증 (폴더 이름 일부 패턴 지원)
python3 tools/run_checks.py 05-mcp-local-codemode 07-plugin-define-guard

# 3) 단일 예제 직접 실행
python3 examples/opencode-v2/23-mcp-sqlite-and-cli-wrapper/check.py
```

### 어떻게 모델 없이 34개를 100% 실제 바이너리로 검증하나?

각 예제의 `check.py`는 모킹된 가짜 opencode가 아니라 **설치된 실제 `opencode v2.6.7` 바이너리**를 구동합니다.

1. **`OpenCodeV2Sandbox`**: 임시 디렉터리에 격리된 `XDG_CONFIG_HOME` / `XDG_DATA_HOME` / `XDG_CACHE_HOME` / `XDG_STATE_HOME`을 만들고 `--standalone`으로 실행해 사용자의 개인 설정·세션 DB를 전혀 건드리지 않습니다.
2. **`FakeLLM`**: 로컬 임시 포트(`127.0.0.1:0`)에 OpenAI 호환 서버를 띄워 결정적인 도구 호출 시퀀스를 반환하고, 실제 `opencode v2.6.7`이 LLM에 전송한 요청 본문(`system`, `tools`, `messages`, HTTP 헤더)을 바이트 단위로 검증합니다.
3. **요구 도구**: `opencode` (`v2.6.7`), `python3` (3.10+), `git` (`V2-03`/`V2-27`/`V2-34`), `node` (`V2-30` 200+ 케이스 단위 테스트).

> **실제 LLM 모델로 직접 대화형 실습을 할 때**: 예제 폴더에서 바로 `opencode run --standalone --auto "..."`을 실행할 수 있으며, 파일을 생성·수정하는 예제(`V2-19`, `V2-27`, `V2-33`, `V2-34` 등)는 저장소를 오염시키지 않도록 각 예제 README의 안내대로 임시 복사본(`/tmp/...`)에서 실행하거나 실행 후 `git status`로 정리하세요.

---

## 추천 학습 순서

1. **핵심 입문 6선 (30분)**: `V2-01` → `V2-02` → `V2-03` → `V2-04` → `V2-05` → `V2-07`
2. **실무 필수 심화**: `V2-15`(5계층 설정) → `V2-16`(`serve` API) → `V2-18`(비동기 `subagent`) → `V2-21`(스킬 거버넌스) → `V2-23`(듀얼 MCP 조인) → `V2-30`(`ctx.options`) → `V2-31`(v1→v2 포팅)
3. **프로덕션 캡스톤**: `V2-32`(세 방식 비교) → `V2-33`(장애 대응 플랫폼) → `V2-34`(CI/PR 게이트 + `--worktree` + `stats --json`)

---

## 1. 마이그레이션, 서비스 · 설정 · 세션 · 에이전트 (8개)

| ID | 폴더 | 검증하는 핵심 개념 (`v2.6.7`) | 난이도 | 가이드 |
|---|---|---|---|---|
| **V2-01** | [01-migration-v1-to-v2](01-migration-v1-to-v2/) | v1(`permission.bash`, `mcp.<name>`) vs v2(`permissions`, `mcp.servers`, JSONC) 자동 정규화 비교 | ★☆☆ | [0. 마이그레이션](../../docs/opencode-v2/guide/00-v1-to-v2-migration.md) |
| **V2-02** | [02-config-layers-policy](02-config-layers-policy/) | 설정 소스 배열(`debug config`), `debug agents`, `effect: "deny"` 정책 강제 | ★★☆ | [1. 서비스·설정](../../docs/opencode-v2/guide/01-service-and-config.md) |
| **V2-03** | [03-standalone-worktree](03-standalone-worktree/) | `--standalone` 격리 + `--worktree --archived --format json` 병렬 작업 공간 | ★☆☆ | [1. 서비스·설정](../../docs/opencode-v2/guide/01-service-and-config.md) |
| **V2-13** | [13-custom-agents-and-commands](13-custom-agents-and-commands/) | 마크다운 커스텀 에이전트(`.opencode/agents/reviewer.md`) 읽기 전용 강제 & `/triage` | ★★☆ | [1. 서비스·설정](../../docs/opencode-v2/guide/01-service-and-config.md) |
| **V2-15** | [15-config-variables-and-precedence](15-config-variables-and-precedence/) | `{env:}`, `{file:}` 치환·`apiKey` `"***"` 마스킹, 정확한 5계층 우선순위, `debug paths` | ★★☆ | [1. 서비스·설정](../../docs/opencode-v2/guide/01-service-and-config.md) |
| **V2-16** | [16-serve-and-http-api](16-serve-and-http-api/) | `opencode serve` 자동 비밀번호·HTTP Basic Auth 401/200, `/api/*`, `/openapi.json`, `api`/`run --server` | ★★☆ | [1. 서비스·설정](../../docs/opencode-v2/guide/01-service-and-config.md) |
| **V2-17** | [17-session-lifecycle-and-fork](17-session-lifecycle-and-fork/) | `--title`, `--file`, `--continue`, `--session`, `--fork`, `--archived` 격리, `export`, `stats`, `delete` | ★☆☆ | [1. 서비스·설정](../../docs/opencode-v2/guide/01-service-and-config.md) |
| **V2-18** | [18-subagent-delegation-and-isolation](18-subagent-delegation-and-isolation/) | 비동기 `subagent` 위임(`<background-result>`), `deny` 도구의 스키마 수준 제거 + 실행 차단 | ★★★ | [1. 서비스·설정](../../docs/opencode-v2/guide/01-service-and-config.md) |

---

## 2. 스킬 (5개)

| ID | 폴더 | 검증하는 핵심 개념 (`v2.6.7`) | 난이도 | 가이드 |
|---|---|---|---|---|
| **V2-04** | [04-skills-hotreload](04-skills-hotreload/) | `.opencode/skills/` + `.agents/skills/` 공용 경로 점진적 공개와 `skill({ id })` 로드 | ★☆☆ | [2. 스킬](../../docs/opencode-v2/guide/02-skills.md) |
| **V2-19** | [19-skill-code-review-and-adr](19-skill-code-review-and-adr/) | 도메인 스킬 팩: `code-review`(`references/` 루브릭) & `adr-writer`(`templates/` 양식) + `<skill_files>` | ★★☆ | [2. 스킬](../../docs/opencode-v2/guide/02-skills.md) |
| **V2-20** | [20-skill-log-analysis-and-secret-scan](20-skill-log-analysis-and-secret-scan/) | 결정적 스크립트 번들 스킬: `log-analysis`(2단계 드릴다운) & `secret-scan`(마스킹·종료 코드 계약) | ★★☆ | [2. 스킬](../../docs/opencode-v2/guide/02-skills.md) |
| **V2-21** | [21-skill-description-and-permissions](21-skill-description-and-permissions/) | good vs bad `description`, `permissions` `allow`/`deny`/`ask`, `disable-model-invocation` 소프트 숨김 실증 | ★★☆ | [2. 스킬](../../docs/opencode-v2/guide/02-skills.md) |
| **V2-22** | [22-skill-dynamic-transform](22-skill-dynamic-transform/) | `ctx.skill.transform(reg)` 가상 `skill://` 주입, 파이프라인 순서, `policies` `skill.use: deny` 결합 | ★★★ | [2. 스킬](../../docs/opencode-v2/guide/02-skills.md) |

---

## 3. MCP & Code Mode (6개)

| ID | 폴더 | 검증하는 핵심 개념 (`v2.6.7`) | 난이도 | 가이드 |
|---|---|---|---|---|
| **V2-05** | [05-mcp-local-codemode](05-mcp-local-codemode/) | `mcp.servers` 로컬 stdio 서버의 Code Mode(`execute`) 호출과 `<tool-repair>` 자동 복구 | ★★☆ | [3. MCP](../../docs/opencode-v2/guide/03-mcp.md) |
| **V2-06** | [06-mcp-remote-reconnect](06-mcp-remote-reconnect/) | 원격 Streamable HTTP MCP, `"oauth": false` + `{env:}` Bearer 인증, `boot-1`→`boot-2` 자동 재연결 | ★★☆ | [3. MCP](../../docs/opencode-v2/guide/03-mcp.md) |
| **V2-23** | [23-mcp-sqlite-and-cli-wrapper](23-mcp-sqlite-and-cli-wrapper/) | 읽기 전용 SQLite + 보안 CLI 래퍼 듀얼 MCP, 단일 `execute` 턴 `Promise.all` 교차 조인 & `enum` 사전 검증 | ★★★ | [3. MCP](../../docs/opencode-v2/guide/03-mcp.md) |
| **V2-24** | [24-mcp-resources-prompts-and-direct](24-mcp-resources-prompts-and-direct/) | `tools.opencode.*` 리소스, 실제 인자 전달 프롬프트, `"codemode": false`, `"disabled": true` vs 무시되는 `"enabled": false` | ★★★ | [3. MCP](../../docs/opencode-v2/guide/03-mcp.md) |
| **V2-25** | [25-mcp-pitfalls-and-recovery](25-mcp-pitfalls-and-recovery/) | stdout 오염·`{env:}` 누락 exit 2·`mcp list` 지연 연결 진단, `<tool-repair>`·JS 예외·`isError: true` 생존성 | ★★☆ | [3. MCP](../../docs/opencode-v2/guide/03-mcp.md) |
| **V2-26** | [26-mcp-dynamic-plugin-transform](26-mcp-dynamic-plugin-transform/) | `ctx.mcp.transform` `reg.set`/`update`/`remove` + `await ctx.mcp.reload()` + 객체 `timeout` 스키마 | ★★★ | [3. MCP](../../docs/opencode-v2/guide/03-mcp.md) |

---

## 4. 플러그인 (`Plugin.define` & 26개 `ctx` 네임스페이스, 11개)

| ID | 폴더 | 검증하는 핵심 개념 (`v2.6.7`) | 난이도 | 가이드 |
|---|---|---|---|---|
| **V2-07** | [07-plugin-define-guard](07-plugin-define-guard/) | `Plugin.define` + `ctx.tool.hook("execute.before")`로 `.env` `read`/`shell` 우회 차단 (`.env.example` 허용) | ★★☆ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| **V2-08** | [08-plugin-audit-shell](08-plugin-audit-shell/) | `ctx.tool.hook("execute.after")` JSONL 감사, `ctx.shell.hook("create.before")` 환경 주입, `ctx.storage` | ★★☆ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| **V2-09** | [09-plugin-policy-events](09-plugin-policy-events/) | `ctx.permission.hook("evaluate")` 셸 파이프라인 AST 분해·동적 `deny` 격상 & `ctx.event.subscribe` | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| **V2-11** | [11-plugin-custom-tool](11-plugin-custom-tool/) | `ctx.tool.transform` `reg.add()`로 커스텀 도구(`team_oncall`) + `output` 스키마·`codemode: false` 등록 | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| **V2-12** | [12-plugin-output-redaction](12-plugin-output-redaction/) | `execute.after`에서 `ev.result.content[].text` 시크릿(API 키·JWT) 자동 마스킹 | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| **V2-14** | [14-plugin-dynamic-transform](14-plugin-dynamic-transform/) | `reg.update("read")` 내장 도구 제자리 설명 보강, `reg.remove("websearch")`, `ctx.agent`/`app` 인트로스펙션 | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| **V2-27** | [27-plugin-vcs-branch-guard](27-plugin-vcs-branch-guard/) | `ctx.vcs` 네이티브 API(`get`/`branch.list`/`status`/`diff({mode})`) 기반 `main` 보호 브랜치 가드 | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| **V2-28** | [28-plugin-format-on-save-and-storage](28-plugin-format-on-save-and-storage/) | `execute.after` 저장 직후 `.py`/`.json` 자동 검증 피드백 + `ctx.storage.scan({ prefix })` 프로세스 간 영속화 | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| **V2-29** | [29-plugin-session-instructions-and-compaction](29-plugin-session-instructions-and-compaction/) | `ctx.session.instructions.entry` 캐시 스냅샷 동결 vs `session.hook("context"\|"compaction")` + `aisdk.hook` | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| **V2-30** | [30-plugin-dangerous-commands-and-options](30-plugin-dangerous-commands-and-options/) | 9개 위험 명령 규칙 표 + 200+ 케이스 `node --test`, `opencode.jsonc` 패키지 디렉터리 `ctx.options` (`enforce`/`audit`) | ★★☆ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| **V2-31** | [31-plugin-v1-to-v2-porting](31-plugin-v1-to-v2-porting/) | v1 5-in-1 플러그인 1:1 포팅, `shell.hook("env")` 무음 미발화 증명, 레거시 v1 파일 fail-open 실증 | ★★☆ | [0. 마이그레이션](../../docs/opencode-v2/guide/00-v1-to-v2-migration.md) · [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |

---

## 5. 종합 캡스톤 (4개)

| ID | 폴더 | 검증하는 핵심 개념 (`v2.6.7`) | 난이도 | 가이드 |
|---|---|---|---|---|
| **V2-10** | [10-combined-team-platform](10-combined-team-platform/) | Policy(`shell: deny`) + Skill + Code Mode MCP + Plugin(범위 가드·감사) 기본 4레이어 통합 | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| **V2-32** | [32-combined-three-ways](32-combined-three-ways/) | 동일 릴리스 검증을 Skill vs Code Mode MCP vs Plugin Tool 3방식으로 구현·결정론·토큰(12개/14KB) 비교 | ★★☆ | [0. 마이그레이션](../../docs/opencode-v2/guide/00-v1-to-v2-migration.md) · [3. MCP](../../docs/opencode-v2/guide/03-mcp.md) |
| **V2-33** | [33-combined-incident-response](33-combined-incident-response/) | 프로덕션 장애 대응: Runbook 스킬 + 2종 MCP 1턴 조인 + 재귀 시크릿 마스킹·경로 탈출 방어 + 전용 에이전트 | ★★★ | [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |
| **V2-34** | [34-combined-pr-gate-worktree](34-combined-pr-gate-worktree/) | CI/PR 게이트: `--worktree` 격리 + 읽기 전용 `pr-reviewer` + VCS/마커 게이트 + `pr_diff_gate` + `stats --json` | ★★★ | [1. 서비스·설정](../../docs/opencode-v2/guide/01-service-and-config.md) · [4. 플러그인](../../docs/opencode-v2/guide/04-plugins.md) |

---

## v1 예제 → v2 예제 빠른 대응표

[examples/opencode-v1/](../opencode-v1/)에서 익힌 패턴의 v2 대응 위치입니다.

| 영역 | v1 예제 | v2 대응 예제 (`v2.6.7`) |
|---|---|---|
| 설정·권한·에이전트 | `C1`~`C8` | `V2-01`, `V2-02`, `V2-03`, `V2-13`, `V2-15`, `V2-16`, `V2-17`, `V2-18` |
| 스킬 | `S1`~`S5` | `V2-04`, `V2-19`, `V2-20`, `V2-21`, `V2-22` |
| MCP | `M1`~`M15` | `V2-05`, `V2-06`, `V2-23`, `V2-24`, `V2-25`, `V2-26` |
| 플러그인 | `P1`~`P12` | `V2-07`, `V2-08`, `V2-09`, `V2-11`, `V2-12`, `V2-14`, `V2-27`~`V2-31` |
| 종합 | `X1`, `X2` | `V2-10`, `V2-32`, `V2-33`, `V2-34` |

---

## 문제 해결이 필요할 때

실전 오류 메시지별 원인·해결표(5계층 우선순위, `debug paths --standalone`, `"enabled": false`, `shell.hook("env")`, `storage.scan({})`, `--worktree` detached HEAD 등)는 [5. 문제 해결 및 진단 가이드](../../docs/opencode-v2/guide/05-troubleshooting.md)를 참고하세요.
