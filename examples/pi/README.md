# pi 예제 목록 (`1.11.0`)

Pi(`@earendil-works/pi-coding-agent`)의 미니멀 코어 철학, Project Trust 경계, Prompt Templates, Skills, MCP 4종 Exposure, QuickJS Codemode, TypeScript Extensions(가드·마스킹·동적 MCP·컨텍스트 주입), Pi Packages, RPC 및 트리형 세션 포크/내보내기를 실제 `pi 1.11.0` 바이너리로 자동 검증하는 예제 14개입니다.

모든 예제는 `python3 tools/run_checks.py pi`로 약 20초 만에 결정적으로 검증할 수 있습니다.
가이드: [docs/pi/guide/](../../docs/pi/guide/) · 발표 메모: [presenter-notes.md](../../docs/pi/presenter-notes.md)

| ID | 폴더 | 무엇을 보여 주나 | 난이도 | 가이드 |
|---|---|---|---|---|
| PI-01 | [01-settings-and-trust](01-settings-and-trust/) | `settings.json` `defaultTools`(`+/-`)와 `--approve`/`--no-approve` Project Trust 경계 | ★☆☆ | [1. 설정·신뢰](../../docs/pi/guide/01-settings-models-and-trust.md) |
| PI-02 | [02-models-and-provider](02-models-and-provider/) | `models.json` OpenAI 호환 커스텀 프로바이더와 `-p --mode json` JSONL 스트림 | ★☆☆ | [1. 설정·신뢰](../../docs/pi/guide/01-settings-models-and-trust.md) |
| PI-03 | [03-prompt-templates](03-prompt-templates/) | `.pi/prompts/review.md` 기본값(`${1:-...}`), 따옴표 인자, `${@:2}` 확장 | ★☆☆ | [2. 프롬프트·스킬](../../docs/pi/guide/02-prompts-and-skills.md) |
| PI-04 | [04-skills-and-manual](04-skills-and-manual/) | `.pi/skills` + `.agents/skills`, `disable-model-invocation: true`, `/skill:name` | ★☆☆ | [2. 프롬프트·스킬](../../docs/pi/guide/02-prompts-and-skills.md) |
| PI-05 | [05-mcp-exposure-modes](05-mcp-exposure-modes/) | `mcp.json` 4종 Exposure(`direct`·`codemode`·`deferred`·`hidden`)와 `pi mcp list --json` | ★★☆ | [3. MCP·Codemode](../../docs/pi/guide/03-mcp-and-codemode.md) |
| PI-06 | [06-codemode-sandbox](06-codemode-sandbox/) | QuickJS `codemode`에서 50개 MCP 결과 필터링 및 `store()`/`load()` 상태 유지 | ★★☆ | [3. MCP·Codemode](../../docs/pi/guide/03-mcp-and-codemode.md) |
| PI-07 | [07-extension-tool-guard](07-extension-tool-guard/) | `pi.on("tool_call")` `{ block: true }` `.env`·위험 명령 차단 + `tool_result` 감사 로그 | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| PI-08 | [08-extension-custom-tool](08-extension-custom-tool/) | `pi.registerTool`(TypeBox), `pi.registerCommand`, `pi.appendEntry` 상태 영속화 | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| PI-09 | [09-pi-package-bundle](09-pi-package-bundle/) | `package.json` `"pi"` 매니페스트 번들링 + `!extensions/legacy.ts` 리소스 필터링 | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| PI-10 | [10-rpc-and-combined](10-rpc-and-combined/) | `pi --mode rpc` JSONL 제어(`get_state`, `get_commands`)와 팀 패키지 통합 | ★★★ | [5. 자동화·해결](../../docs/pi/guide/05-automation-and-troubleshooting.md) |
| PI-11 | [11-extension-context-and-input](11-extension-context-and-input/) | `before_agent_start` 동적 컨텍스트 주입과 `input` 단축 문법(`?quick`) 변환 | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| PI-12 | [12-extension-output-redaction](12-extension-output-redaction/) | `tool_result` 훅으로 로그 속 API 키·Bearer JWT 모델 전달 전 자동 마스킹 | ★★☆ | [4. 확장·패키지](../../docs/pi/guide/04-extensions-and-packages.md) |
| PI-13 | [13-extension-dynamic-mcp](13-extension-dynamic-mcp/) | `pi.registerMcpServer()` 동적 MCP 등록 & `codemode` `parentToolCallId` 추적 | ★★★ | [3. MCP·Codemode](../../docs/pi/guide/03-mcp-and-codemode.md) |
| PI-14 | [14-session-tree-fork-export](14-session-tree-fork-export/) | 트리형 JSONL 영속 세션, `--fork` 원본 보존 분기, `--export` 단일 HTML 생성 | ★★☆ | [0. 철학·아키텍처](../../docs/pi/guide/00-philosophy-and-architecture.md) |
