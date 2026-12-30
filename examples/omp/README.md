# omp 예제 목록 (`19.8.11`)

Oh-My-Pi(`omp`)의 YAML 설정·프로필, `render-system`/`toks` 컨텍스트 투명성, TTSR(정규식 & Tree-sitter `astCondition`) 단위 테스트·코드 스캔, 스킬 필터링, 번들 서브에이전트 추출, `.omp/mcp.json` + `--only-mcp`, `ExtensionAPI`(가드·컨텍스트 주입·출력 마스킹), 커스텀 시스템 프롬프트 템플릿, 도구 표면 잠금, `--output-schema` CI 강제 출력을 실제 `omp/19.8.11` 바이너리로 자동 검증하는 예제 14개입니다.

모든 예제는 `python3 tools/run_checks.py omp`로 결정적으로 검증할 수 있습니다.
가이드: [docs/omp/guide/](../../docs/omp/guide/) · 발표 메모: [presenter-notes.md](../../docs/omp/presenter-notes.md)

| ID | 폴더 | 무엇을 보여 주나 | 난이도 | 가이드 |
|---|---|---|---|---|
| OMP-01 | [01-config-and-profiles](01-config-and-profiles/) | `config.yml` 계층, `--scope project`, `--config` 오버레이, 격리 경로 | ★☆☆ | [1. 설정·모델](../../docs/omp/guide/01-config-profiles-and-models.md) |
| OMP-02 | [02-render-system-toks](02-render-system-toks/) | `omp render-system`(`-p`, `--no-project`, `--tool`)과 `omp toks` 오프라인 계측 | ★☆☆ | [0. 아키텍처·도구](../../docs/omp/guide/00-architecture-and-tools.md) |
| OMP-03 | [03-ttsr-regex-guard](03-ttsr-regex-guard/) | `.omp/rules/` TTSR(`condition`, `scope: tool:edit(*.ts)`) 작성과 `omp ttsr test` | ★★☆ | [2. 규칙·TTSR](../../docs/omp/guide/02-rules-and-ttsr.md) |
| OMP-04 | [04-ttsr-agent-and-scan](04-ttsr-agent-and-scan/) | `agents:` 스코프별 TTSR 평가(`--agent scout`)와 `omp ttsr scan` 코드베이스 스캔 | ★★☆ | [2. 규칙·TTSR](../../docs/omp/guide/02-rules-and-ttsr.md) |
| OMP-05 | [05-skills-and-filtering](05-skills-and-filtering/) | `.omp/skills` + `.agents/skills` 탐지, `--skills` 글롭 필터링, `--no-skills` | ★☆☆ | [3. 스킬·MCP](../../docs/omp/guide/03-skills-and-mcp.md) |
| OMP-06 | [06-agents-unpack-custom](06-agents-unpack-custom/) | `omp agents unpack` 번들 서브에이전트 5종 추출과 커스텀 `.omp/agents/auditor.md` | ★★☆ | [4. 확장·에이전트](../../docs/omp/guide/04-extensions-plugins-and-agents.md) |
| OMP-07 | [07-mcp-and-only-mcp](07-mcp-and-only-mcp/) | `.omp/mcp.json` 로컬 stdio 서버 등록과 `--only-mcp` 선택 로딩 | ★★☆ | [3. 스킬·MCP](../../docs/omp/guide/03-skills-and-mcp.md) |
| OMP-08 | [08-extension-tool-guard](08-extension-tool-guard/) | `ExtensionAPI` `-e` 가드(`.env` 차단)와 JSONL 감사 로그 | ★★☆ | [4. 확장·에이전트](../../docs/omp/guide/04-extensions-plugins-and-agents.md) |
| OMP-09 | [09-headless-output-schema](09-headless-output-schema/) | `--output-schema` strict 모드의 `yield` 스키마 강제와 위반 시 exit 4 | ★★☆ | [5. 보안·해결](../../docs/omp/guide/05-security-and-troubleshooting.md) |
| OMP-10 | [10-combined-engineering](10-combined-engineering/) | `config.yml` + TTSR + Skill + MCP + Extension 통합 팀 엔지니어링 셋업 | ★★★ | [5. 보안·해결](../../docs/omp/guide/05-security-and-troubleshooting.md) |
| OMP-11 | [11-ttsr-ast-condition](11-ttsr-ast-condition/) | Tree-sitter `astCondition` TTSR — 주석·문자열 오탐 없이 실제 코드 노드만 포착 | ★★★ | [2. 규칙·TTSR](../../docs/omp/guide/02-rules-and-ttsr.md) |
| OMP-12 | [12-extension-context-and-redaction](12-extension-context-and-redaction/) | `before_agent_start` 동적 컨텍스트 주입 & `tool_result` 시크릿 자동 마스킹 | ★★☆ | [4. 확장·에이전트](../../docs/omp/guide/04-extensions-plugins-and-agents.md) |
| OMP-13 | [13-custom-system-prompt-template](13-custom-system-prompt-template/) | `--system-prompt-template` 경량화 & `--append-system-prompt` 토큰 절감 확인 | ★★☆ | [1. 설정·모델](../../docs/omp/guide/01-config-profiles-and-models.md) |
| OMP-14 | [14-tools-and-approval-controls](14-tools-and-approval-controls/) | `ast_edit`/`eval` 내장 도구 조회 및 `--no-tools --tools read,grep` 표면 잠금 | ★★☆ | [0. 아키텍처·도구](../../docs/omp/guide/00-architecture-and-tools.md) |
