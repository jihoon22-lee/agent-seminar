# pi 예제 모음 (`1.11.0`, 총 34개)

Pi(`@earendil-works/pi-coding-agent`, **`pi 1.11.0`**)의 모든 핵심 철학과 실무 패턴 — Minimal Core(기본 4개 도구)·트리형 JSONL 세션, `settings.json` 우선순위·`models.json`·Virtual Model 라우터·Project Trust 경계, Prompt Templates·`@file`·`registerFlag`·도메인 스킬 팩, **MCP 4종 `exposure` & QuickJS `codemode` 샌드박스**, Streamable HTTP 재연결·장애 격리, TypeScript `ExtensionAPI`(도구 가드·시크릿 재귀 마스킹·내장 도구 오버라이드·`context`/컴팩션·VCS/포맷 가드·9대 위험 명령 200+ 단위 테스트·동적 도구/MCP 핫스왑·TUI 테마/RPC UI), Pi Packages 수명주기, 양방향 `--mode rpc`, DIY 병렬 서브에이전트 워커 풀, 그리고 7계층 프로덕션 장애 대응·CI 캡스톤까지 — 을 **실제 `pi 1.11.0` 바이너리 + `FakeLLM` 샌드박스**로 결정적 자동 검증하는 34개 예제입니다.

- 교과서 가이드: [docs/pi/guide/](../../docs/pi/guide/)
- 발표자 매뉴얼: [docs/pi/presenter-notes.md](../../docs/pi/presenter-notes.md)

---

## 빠른 실행 (모델 한도 · 인터넷 불필요)

모든 예제는 격리된 `PiSandbox`(`--agent-dir` / `PI_CODING_AGENT_DIR` + `PI_OFFLINE=1` + 임시 세션 디렉터리)와 로컬 `FakeLLM`을 사용하므로 사용자의 `~/.pi/agent/` 설정·자격 증명·세션 기록을 전혀 건드리지 않고 100% 결정적으로 검증됩니다.

```bash
# 1) 34개 전체 예제 일괄 검증 (약 1~2분)
python3 tools/run_checks.py pi

# 2) 특정 예제만 선택 검증 (폴더 이름 일부 패턴 지원)
python3 tools/run_checks.py 05-mcp-exposure-modes 16-virtual-model-router 34-combined

# 3) 단일 예제 직접 실행
python3 examples/pi/22-codemode-discovery-and-limits/check.py
```

### 어떻게 모델 없이 34개를 100% 실제 `pi 1.11.0` 바이너리로 검증하나?

각 예제의 `check.py`는 모킹된 가짜 하네스가 아니라 **설치된 실제 `pi 1.11.0` 바이너리**를 구동합니다.

1. **`PiSandbox`**([tools/harness_test.py](../../tools/harness_test.py)): 임시 디렉터리에 격리된 `PI_CODING_AGENT_DIR`과 `PI_CODING_AGENT_SESSION_DIR`을 만들고 `PI_OFFLINE=1`, `--no-session`(필요 시 영속 세션 디렉터리)으로 실행해 개인 `~/.pi/agent/` 및 `trust.json`을 일절 건드리지 않습니다.
2. **`FakeLLM`**([tools/fake_llm.py](../../tools/fake_llm.py)): 로컬 임시 포트(`127.0.0.1:0`)에 OpenAI 호환 서버를 띄워 임시 `models.json`에 등록한 뒤, 결정적인 도구 호출 시퀀스를 반환하고 실제 `pi 1.11.0`이 LLM에 보낸 HTTP 요청(`model`, `messages`, `tools`, `systemPrompt`)과 JSONL/RPC 이벤트를 바이트 단위로 검증합니다.
3. **요구 도구**: `pi` (`1.11.0`), `python3` (3.10+), `git` (`PI-27`), `node` (`PI-28` 200+ 케이스 `node --test`).

> **실제 LLM 모델로 직접 대화형 실습을 할 때**: 각 예제 폴더에서 `pi --approve` 또는 `pi --approve -p "..."`을 실행할 수 있습니다. 파일을 쓰거나 로컬 설정을 수정하는 예제(`PI-20`, `PI-27`, `PI-30`, `PI-34` 등)는 각 예제 README의 안내대로 임시 복사본(`/tmp/...`)에서 실행하거나 실행 후 `git status`로 정리하세요.

---

## 추천 학습 순서

1. **핵심 입문 8선 (30분)**: `PI-01` → `PI-02` → `PI-03` → `PI-04` → `PI-05` → `PI-06` → `PI-07` → `PI-14`
2. **실무 필수 심화 (반나절)**: `PI-15`(설정 우선순위·셸) → `PI-16`(가상 모델 라우터) → `PI-17`(Trust 보안 매트릭스) → `PI-18`(도메인 스킬 팩) → `PI-20`(HTTP MCP) → `PI-21`(SQLite+CLI 조인) → `PI-22`(Codemode 52.5% 절감) → `PI-25`(내장 `read` 오버라이드) → `PI-28`(위험 명령 200+ 테스트) → `PI-30`(패키지 수명주기)
3. **고급 아키텍처 & 프로덕션 캡스톤**: `PI-24`(동적 도구·MCP 핫스왑) → `PI-26`(비파괴 프루닝·컴팩션) → `PI-31`(양방향 RPC·`steer`) → `PI-32`(DIY 병렬 서브에이전트) → `PI-33`(3방식 정량 비교) → `PI-34`(7계층 장애 대응·CI 플랫폼)

---

## 1. 철학 · 설정 · 모델 · Project Trust · 세션 (7개)

| ID | 폴더 | 검증하는 핵심 개념 (`pi 1.11.0`) | 난이도 | 가이드 |
|---|---|---|---|---|
| **PI-01** | [01-settings-and-trust](01-settings-and-trust/) | 기본 4도구(`read`/`bash`/`edit`/`write`), `defaultTools` `+/-` 델타, `--approve` vs `--no-approve` | ★☆☆ | [1. 설정·모델·신뢰](../../docs/pi/guide/01-settings-models-and-trust.md) |
| **PI-02** | [02-models-and-provider](02-models-and-provider/) | `models.json` OpenAI 호환 커스텀 프로바이더와 `-p --mode json` JSONL 이벤트 스트림 | ★☆☆ | [1. 설정·모델·신뢰](../../docs/pi/guide/01-settings-models-and-trust.md) |
| **PI-14** | [14-session-tree-fork-export](14-session-tree-fork-export/) | 트리형 JSONL 영속 세션(`id`/`parentId`), `--fork` 원본 보존 분기, `--export` 단일 HTML 생성 | ★★☆ | [0. 철학·아키텍처](../../docs/pi/guide/00-philosophy-and-architecture.md) |
| **PI-15** | [15-settings-precedence-and-shell](15-settings-precedence-and-shell/) | 전역 vs 프로젝트 병합·교체 규칙, `shellCommandPrefix`·별칭 확장, `AGENTS.md`/`APPEND_SYSTEM.md`/`--append-system-prompt` | ★★☆ | [1. 설정·모델·신뢰](../../docs/pi/guide/01-settings-models-and-trust.md) |
| **PI-16** | [16-virtual-model-router](16-virtual-model-router/) | `pi.registerVirtualModel` 의도·thinking·sticky continuation·세션 상태(`pi.virtual-model-state`) 동적 라우팅 | ★★★ | [1. 설정·모델·신뢰](../../docs/pi/guide/01-settings-models-and-trust.md) |
| **PI-17** | [17-project-trust-boundary-matrix](17-project-trust-boundary-matrix/) | 8개 리소스 Trust 경계 매트릭스, 자가 승인 차단, 전역 가드 유지, `AGENTS.md` + `--no-context-files` | ★★☆ | [1. 설정·모델·신뢰](../../docs/pi/guide/01-settings-models-and-trust.md) |

*(참고: `PI-24`의 `pi.registerProvider()` 동적 프로바이더 등록도 1장·4장에서 함께 다룹니다.)*

---

## 2. 프롬프트 템플릿 · `@file` · 스킬 (4개)

| ID | 폴더 | 검증하는 핵심 개념 (`pi 1.11.0`) | 난이도 | 가이드 |
|---|---|---|---|---|
| **PI-03** | [03-prompt-templates](03-prompt-templates/) | `.pi/prompts/review.md` 위치 인자(`$1`), 기본값(`${1:-...}`), 따옴표 인자, `${@:2}` 확장 | ★☆☆ | [2. 프롬프트·스킬](../../docs/pi/guide/02-prompts-and-skills.md) |
| **PI-04** | [04-skills-and-manual](04-skills-and-manual/) | `.pi/skills/` + `.agents/skills/` 공용 경로 탐지, `disable-model-invocation: true`, `/skill:name` | ★☆☆ | [2. 프롬프트·스킬](../../docs/pi/guide/02-prompts-and-skills.md) |
| **PI-18** | [18-skill-domain-pack-and-scripts](18-skill-domain-pack-and-scripts/) | 4종 도메인 스킬 팩(`references/`·`templates/`·결정적 `scripts/`), `--no-skills --skill`, good vs bad `description` | ★★☆ | [2. 프롬프트·스킬](../../docs/pi/guide/02-prompts-and-skills.md) |
| **PI-19** | [19-prompt-templates-and-at-files](19-prompt-templates-and-at-files/) | 중첩 폴더(`settings.prompts`), `${@:2:2}`·`\"` 이스케이프, `@file` 첨부 함정, `pi.registerFlag` boolean CLI 파싱 함정 | ★★☆ | [2. 프롬프트·스킬](../../docs/pi/guide/02-prompts-and-skills.md) |

---

## 3. MCP & QuickJS Codemode (7개)

| ID | 폴더 | 검증하는 핵심 개념 (`pi 1.11.0`) | 난이도 | 가이드 |
|---|---|---|---|---|
| **PI-05** | [05-mcp-exposure-modes](05-mcp-exposure-modes/) | `mcp.json` 4종 `exposure`(`direct`·`codemode`·`deferred`·`hidden`), `toolExposure`, `pi mcp list --json` | ★★☆ | [3. MCP·Codemode](../../docs/pi/guide/03-mcp-and-codemode.md) |
| **PI-06** | [06-codemode-sandbox](06-codemode-sandbox/) | QuickJS `codemode` 50개 서비스→5개 필터링, `store()`/`load()` 다중 턴 상태, `api()` | ★★☆ | [3. MCP·Codemode](../../docs/pi/guide/03-mcp-and-codemode.md) |
| **PI-13** | [13-extension-dynamic-mcp](13-extension-dynamic-mcp/) | `pi.registerMcpServer()` 조건부 동적 MCP 등록 & `codemode` 내부 호출의 `parentToolCallId` 추적 | ★★★ | [3. MCP·Codemode](../../docs/pi/guide/03-mcp-and-codemode.md) |
| **PI-20** | [20-mcp-http-and-cli-lifecycle](20-mcp-http-and-cli-lifecycle/) | Streamable HTTP MCP, `pi mcp add/list/remove`, `--bearer-token-env-var`, 리소스 읽기, HTTP 404 재초기화 복구 | ★★★ | [3. MCP·Codemode](../../docs/pi/guide/03-mcp-and-codemode.md) |
| **PI-21** | [21-mcp-sqlite-and-cli-wrapper-codemode](21-mcp-sqlite-and-cli-wrapper-codemode/) | 읽기 전용 SQLite + 보안 CLI 래퍼 듀얼 MCP, 단일 `codemode` 턴 `Promise.all` 교차 조인 | ★★★ | [3. MCP·Codemode](../../docs/pi/guide/03-mcp-and-codemode.md) |
| **PI-22** | [22-codemode-discovery-and-limits](22-codemode-discovery-and-limits/) | `api()`/`searchTools()`/`ALL_TOOLS`, `store()` 롤백, `// @options` 1번 줄 제약, **16도구 52.5% 절감 실측** | ★★★ | [3. MCP·Codemode](../../docs/pi/guide/03-mcp-and-codemode.md) |
| **PI-23** | [23-mcp-pitfalls-and-recovery](23-mcp-pitfalls-and-recovery/) | stdout 오염·stderr 크래시·레거시 `sse` 거부 진단, 다중 서버 장애 격리, `isError: true` 복구, 4종 대조 | ★★☆ | [3. MCP·Codemode](../../docs/pi/guide/03-mcp-and-codemode.md) |

---

## 4. TypeScript Extensions · TUI · Pi Packages (12개)

| ID | 폴더 | 검증하는 핵심 개념 (`pi 1.11.0`) | 난이도 | 가이드 |
|---|---|---|---|---|
| **PI-07** | [07-extension-tool-guard](07-extension-tool-guard/) | `pi.on("tool_call")` `{ block: true }` `.env`·위험 `bash` 차단(`isToolCallEventType`) + `tool_result` JSONL 감사 | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| **PI-08** | [08-extension-custom-tool](08-extension-custom-tool/) | `pi.registerTool`(`typebox`), `pi.registerCommand`, `pi.appendEntry` 세션 트리 상태 영속화 | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| **PI-09** | [09-pi-package-bundle](09-pi-package-bundle/) | `package.json` `"pi"` 매니페스트, `peerDependencies: "*"`, `!extensions/legacy.ts` 리소스 필터링 | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| **PI-11** | [11-extension-context-and-input](11-extension-context-and-input/) | `before_agent_start` 동적 `systemPrompt` 주입 & `input` 훅 단축 문법(`?quick`) `transform` | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| **PI-12** | [12-extension-output-redaction](12-extension-output-redaction/) | `tool_result` 훅으로 로그 속 `sk-live-*` API 키·Bearer JWT 모델 전달 전 자동 마스킹 | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| **PI-24** | [24-extension-dynamic-tools-and-mcp](24-extension-dynamic-tools-and-mcp/) | `setActiveTools`/`defaultActive: false` 단계별 게이팅, `registerMcpServer`/`unregisterMcpServer` 핫스왑, `registerProvider` | ★★★ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| **PI-25** | [25-extension-builtin-tool-override](25-extension-builtin-tool-override/) | 내장 `read` 오버라이드(경로 감옥·`realpathSync`·`truncateHead`·감사 헤더), `--no-builtin-tools` vs `--no-tools` | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| **PI-26** | [26-extension-compaction-and-context-hook](26-extension-compaction-and-context-hook/) | `context` 비파괴 프루닝, `session_before_compact` 커스텀 요약(`keepRecentTokens`), `appendEntry` + `getBranch()` 복원 | ★★★ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| **PI-27** | [27-extension-vcs-branch-and-format-guard](27-extension-vcs-branch-and-format-guard/) | `pi.exec` Git 보호 브랜치 가드, 저장 후 `.py`/`.json` 문법 피드백, 확장 간 `pi.events` 감사 버스 | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| **PI-28** | [28-extension-danger-rules-and-testing](28-extension-danger-rules-and-testing/) | 9대 위험 명령 순수 규칙 엔진 + `node --test` 200+ 케이스, `--guard-mode enforce\|audit` 플래그 | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| **PI-29** | [29-tui-themes-keybindings-and-rpc-ui](29-tui-themes-keybindings-and-rpc-ui/) | 58토큰 OKHSL 테마(`--theme`/`--use-theme`), `keybindings.json`, RPC `extension_ui_request`/`response` 왕복 | ★★★ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) · [5. 자동화·해결](../../docs/pi/guide/05-automation-and-troubleshooting.md) |
| **PI-30** | [30-package-install-lifecycle-and-filtering](30-package-install-lifecycle-and-filtering/) | `pi install/list/remove -l` 전체 수명주기, 객체 형태 glob/`!pattern` 리소스 필터링(베어 디렉터리 함정) | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |

---

## 5. 헤드리스 RPC · DIY 서브에이전트 · 종합 캡스톤 (5개)

| ID | 폴더 | 검증하는 핵심 개념 (`pi 1.11.0`) | 난이도 | 가이드 |
|---|---|---|---|---|
| **PI-10** | [10-rpc-and-combined](10-rpc-and-combined/) | `pi --mode rpc` 기본 JSONL 제어(`get_state`, `get_commands`, `prompt`)와 팀 리소스 통합 | ★★★ | [5. 자동화·해결](../../docs/pi/guide/05-automation-and-troubleshooting.md) |
| **PI-31** | [31-rpc-bidirectional-control-and-steer](31-rpc-bidirectional-control-and-steer/) | 양방향 RPC(`id` 상관관계, `set_thinking_level`, 직접 `bash`, 실시간 `steer`, `agent_settled`, `new_session`, EOF 종료) | ★★★ | [5. 자동화·해결](../../docs/pi/guide/05-automation-and-troubleshooting.md) |
| **PI-32** | [32-diy-subagent-worker-pool](32-diy-subagent-worker-pool/) | Minimal Core 실전: `delegate_workers`로 읽기 전용 병렬 `pi` 워커 풀 조립 + Bun `/$bunfs/root/` 자기 호출 방어 | ★★★ | [0. 철학·아키텍처](../../docs/pi/guide/00-philosophy-and-architecture.md) · [5. 자동화·해결](../../docs/pi/guide/05-automation-and-troubleshooting.md) |
| **PI-33** | [33-combined-three-ways-comparison](33-combined-three-ways-comparison/) | 동일 릴리스 감사를 Skill(2,956 B) vs Codemode MCP(4,767 B 고정) vs Extension(3,369 B) 3방식 정량 비교 | ★★☆ | [0. 철학·아키텍처](../../docs/pi/guide/00-philosophy-and-architecture.md) · [3. MCP·Codemode](../../docs/pi/guide/03-mcp-and-codemode.md) |
| **PI-34** | [34-combined-incident-and-ci-platform](34-combined-incident-and-ci-platform/) | 최종 7계층 캡스톤: Trust + Settings + Skill/Prompt + Dual Codemode MCP + 재귀 마스킹(`structuredContent`) + HTML 보고서 | ★★★ | [5. 자동화·해결](../../docs/pi/guide/05-automation-and-troubleshooting.md) |

---

## OpenCode v2 ↔ Pi 예제 빠른 대응표

[examples/opencode-v2/](../opencode-v2/)의 패턴을 Pi `1.11.0`으로 옮겨 보려면 아래 표를 따라가세요.

| 주제 | OpenCode v2 (`v2.6.7`) | Pi 대응 예제 (`1.11.0`) | 핵심 설계 차이 |
|---|---|---|---|
| 설정·우선순위·신뢰 | `V2-02`, `V2-15` | `PI-01`, `PI-15`, `PI-17` | 5계층 정책 엔진 vs 전역+프로젝트 + **Project Trust** |
| 모델 라우팅·프로바이더 | `V2-01`, `V2-29` | `PI-02`, `PI-16`, `PI-24` | `models.json` + **`registerVirtualModel`** + `registerProvider` |
| 세션·분기·내보내기 | `V2-17` | `PI-14`, `PI-26` | SQLite 세션 vs **트리형 JSONL + `--export` 단일 HTML** |
| 서브에이전트·격리 | `V2-03`, `V2-18` | `PI-32` | 내장 `subagent`/`--worktree` vs **DIY 병렬 워커 풀 확장** |
| 프롬프트·스킬 | `V2-04`, `V2-19`~`V2-22` | `PI-03`, `PI-04`, `PI-18`, `PI-19` | `skill({ id })` 도구 vs `read` 직접 열람·`/skill:name`·정식 `disable-model-invocation` |
| MCP & Code Mode | `V2-05`, `V2-06`, `V2-23`~`V2-26` | `PI-05`, `PI-06`, `PI-13`, `PI-20`~`PI-24` | `execute` vs **QuickJS `codemode` + 4종 `exposure` + `store()`/`load()`** |
| 확장/플러그인·패키지 | `V2-07`~`V2-14`, `V2-27`~`V2-31` | `PI-07`~`PI-09`, `PI-11`, `PI-12`, `PI-24`~`PI-30` | `Plugin.define(ctx)` vs **`ExtensionAPI(pi)` + `typebox` + Pi Packages** |
| 자동화·3방식·캡스톤 | `V2-10`, `V2-16`, `V2-32`~`V2-34` | `PI-10`, `PI-31`, `PI-33`, `PI-34` | `serve` HTTP API vs **`--mode rpc` 양방향 JSONL + TS SDK** |

---

## 문제 해결이 필요할 때

실전 오류와 `pi 1.11.0` 실측 함정(`--approve`, `typebox` import, boolean 커스텀 플래그 파싱, `APPEND_SYSTEM.md` 대체, `ALL_TOOLS` 첫 턴 비동기, `keepRecentTokens`, `structuredContent` 보존, `getPiInvocation` Bun 가상 경로 등)은 [5. 자동화 및 문제 해결 가이드](../../docs/pi/guide/05-automation-and-troubleshooting.md)를 참고하세요.
