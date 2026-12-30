# omp 예제 목록 (`19.8.11`, 총 34개)

Oh-My-Pi(`omp`)의 설정, TTSR, 스킬, MCP, 확장, 서브에이전트, 자동화 기능을 **설치된 실제 `omp/19.8.11` 바이너리**로 하나씩 확인하는 예제입니다. 폴더마다 `check.py`가 있어 설명한 동작이 내 PC에서도 그대로 나오는지 바로 검증할 수 있습니다(전체 34개, 체크 279개).

- 가이드: [docs/omp/guide/](../../docs/omp/guide/)
- 발표 메모: [docs/omp/presenter-notes.md](../../docs/omp/presenter-notes.md)

---

## 빠른 실행 (모델 사용량·인터넷 불필요)

```bash
# 34개 전체 (순서대로 실행하면 약 3~4분)
python3 tools/run_checks.py omp

# 일부만: 폴더 이름의 일부를 적습니다
python3 tools/run_checks.py 03-ttsr 17-ast-grep 34-combined-ci

# 하나만 직접 실행
python3 examples/omp/22-bash-and-tool-interceptors/check.py
```

### 모델 없이 어떻게 검증하나요?

1. **`OmpSandbox`**([tools/harness_test.py](../../tools/harness_test.py))가 임시 `PI_CODING_AGENT_DIR`를 만들어 실행하므로 `~/.omp/agent`의 설정·로그인·세션을 건드리지 않습니다.
2. **`FakeLLM`**([tools/fake_llm.py](../../tools/fake_llm.py))이 로컬 포트에서 모델 역할을 합니다. 정해 둔 도구 호출을 돌려주고, omp가 실제로 보낸 요청(시스템 프롬프트, 도구 목록, 메시지)을 기록해 검사합니다.
3. **필요한 도구**: `omp` 19.8.11, `python3` 3.10 이상, `git`(`OMP-22`, `27`, `31`, `34`), `node`(`OMP-28`의 `node --test`).

> 실제 모델로 직접 써 볼 때는 예제 폴더를 `/tmp`에 복사해서 실행하세요. omp의 기본 승인 모드는 `yolo`라 파일 수정과 명령 실행을 묻지 않고 진행합니다. 처음에는 `--approval-mode write`나 `always-ask`를 권합니다.

---

## 추천 학습 순서

1. **처음 30분**: `OMP-02` → `OMP-01` → `OMP-03` → `OMP-05` → `OMP-07` → `OMP-08` → `OMP-09`
2. **팀에 도입하기 전 반나절**: `OMP-15`(설정 계층) → `OMP-16`(모델·비용) → `OMP-20`(AST 규칙) → `OMP-22`(설정 가드) → `OMP-23`(스킬 관리) → `OMP-24`(MCP 운영) → `OMP-28`(가드 테스트)
3. **플랫폼 구축**: `OMP-25` → `OMP-26` → `OMP-29`(RPC) → `OMP-30`(병렬 서브에이전트) → `OMP-31`(워크트리) → `OMP-33`(방식 비교) → `OMP-34`(CI 파이프라인)

---

## 1. 아키텍처 · 내장 도구 · 세션 (5개)

가이드: [0. 아키텍처·도구](../../docs/omp/guide/00-architecture-and-tools.md)

| ID | 폴더 | 무엇을 확인하나 | 난이도 |
|---|---|---|---|
| **OMP-02** | [02-render-system-toks](02-render-system-toks/) | `omp render-system`과 `omp toks`로 모델에 보낼 프롬프트와 토큰 수를 모델 호출 없이 확인 | ★☆☆ |
| **OMP-14** | [14-tools-and-approval-controls](14-tools-and-approval-controls/) | `--no-tools --tools read,grep`으로 도구를 두 개만 남겨 읽기 전용으로 잠그기 | ★★☆ |
| **OMP-17** | [17-ast-grep-and-ast-edit-refactoring](17-ast-grep-and-ast-edit-refactoring/) | `ast_grep` 구조 검색과 `ast_edit` 2단계 수정(미리보기 → `resolve`/`reject`) | ★★☆ |
| **OMP-18** | [18-eval-stateful-py-js-cells](18-eval-stateful-py-js-cells/) | 턴이 바뀌어도 변수가 남는 `eval` Python·JS 셀, `reset: true`, `omp read` 줄 범위·jq 조회 | ★★☆ |
| **OMP-19** | [19-checkpoint-rewind-and-session-transfer](19-checkpoint-rewind-and-session-transfer/) | `checkpoint`/`rewind`로 탐색 기록 걷어내기, 세션 이어 하기·분기·`pack`/`unpack` 이관 | ★★★ |

---

## 2. 설정 · 프로필 · 모델 라우팅 (4개)

가이드: [1. 설정·모델](../../docs/omp/guide/01-config-profiles-and-models.md)

| ID | 폴더 | 무엇을 확인하나 | 난이도 |
|---|---|---|---|
| **OMP-01** | [01-config-and-profiles](01-config-and-profiles/) | 전역 → 프로젝트 → `--config` 순서의 YAML 설정 계층과 격리 경로 | ★☆☆ |
| **OMP-13** | [13-custom-system-prompt-template](13-custom-system-prompt-template/) | `--system-prompt-template`로 기본 프롬프트를 줄이고 `--append-system-prompt`로 덧붙이기 | ★★☆ |
| **OMP-15** | [15-config-overlays-and-workspaces](15-config-overlays-and-workspaces/) | `--config` 반복 적용, `contextFiles.extra`, `--add-dir`, `--profile`과 `PI_CODING_AGENT_DIR`의 우선순위 | ★★☆ |
| **OMP-16** | [16-model-roles-presets-and-cost-guard](16-model-roles-presets-and-cost-guard/) | `modelRoles`·`modelPresets`, `--prewalk`/`--plan-yolo`, `--max-cost` 초과 시 exit 3 | ★★☆ |

---

## 3. Rules · TTSR (5개)

가이드: [2. 규칙·TTSR](../../docs/omp/guide/02-rules-and-ttsr.md)

| ID | 폴더 | 무엇을 확인하나 | 난이도 |
|---|---|---|---|
| **OMP-03** | [03-ttsr-regex-guard](03-ttsr-regex-guard/) | 정규식 `condition`과 `scope`로 규칙을 쓰고 `omp ttsr test`로 단위 테스트 | ★★☆ |
| **OMP-04** | [04-ttsr-agent-and-scan](04-ttsr-agent-and-scan/) | `agents:`로 특정 서브에이전트에만 적용, `omp ttsr scan`으로 기존 코드 검사 | ★★☆ |
| **OMP-11** | [11-ttsr-ast-condition](11-ttsr-ast-condition/) | 주석과 문자열은 건너뛰는 Tree-sitter `astCondition` 규칙 | ★★★ |
| **OMP-20** | [20-ttsr-multilang-ast-catalog](20-ttsr-multilang-ast-catalog/) | TypeScript·Python·Go용 AST 규칙 5종과 정규식 오탐 비교 | ★★★ |
| **OMP-21** | [21-ttsr-sources-globs-and-live-stream](21-ttsr-sources-globs-and-live-stream/) | `text`/`thinking`/`tool` 소스, `globs`·`agents` 조합, `contextMode`·`interruptMode`·`repeatMode`의 실제 스트림 동작 | ★★★ |

---

## 4. 스킬 · MCP (4개)

가이드: [3. 스킬·MCP](../../docs/omp/guide/03-skills-and-mcp.md)

| ID | 폴더 | 무엇을 확인하나 | 난이도 |
|---|---|---|---|
| **OMP-05** | [05-skills-and-filtering](05-skills-and-filtering/) | `.omp/skills`와 공용 `.agents/skills` 탐색, `--skills` 글롭 필터, `--no-skills` | ★☆☆ |
| **OMP-07** | [07-mcp-and-only-mcp](07-mcp-and-only-mcp/) | `.omp/mcp.json` stdio 서버 등록과 `--only-mcp` 선택 로딩 | ★★☆ |
| **OMP-23** | [23-skill-domain-pack-and-governance](23-skill-domain-pack-and-governance/) | 리뷰·ADR·로그 분석·시크릿 스캔 스킬 4종과 `skills.*` 차단·허용·수동 전용 설정 | ★★☆ |
| **OMP-24** | [24-mcp-http-dual-servers-and-pitfalls](24-mcp-http-dual-servers-and-pitfalls/) | 읽기 전용 SQLite, 안전한 CLI 래퍼, Bearer 인증 HTTP 서버, 고장 난 서버 격리 | ★★★ |

---

## 5. 확장 · 플러그인 · 서브에이전트 (10개)

가이드: [4. 확장·에이전트](../../docs/omp/guide/04-extensions-plugins-and-agents.md)

| ID | 폴더 | 무엇을 확인하나 | 난이도 |
|---|---|---|---|
| **OMP-06** | [06-agents-unpack-custom](06-agents-unpack-custom/) | `omp agents unpack`으로 번들 에이전트 5종 꺼내기, 커스텀 `auditor` 추가 | ★★☆ |
| **OMP-08** | [08-extension-tool-guard](08-extension-tool-guard/) | `-e` 확장으로 `.env` 읽기를 차단하고 JSONL 감사 로그 남기기 | ★★☆ |
| **OMP-12** | [12-extension-context-and-redaction](12-extension-context-and-redaction/) | `before_agent_start`로 컨텍스트 주입, `tool_result`에서 시크릿 마스킹 | ★★☆ |
| **OMP-25** | [25-extension-custom-tool-and-schemas](25-extension-custom-tool-and-schemas/) | `pi.typebox`/`pi.zod` 커스텀 도구, 플래그·슬래시 명령, 단계별 도구 전환과 세션 복원 | ★★★ |
| **OMP-26** | [26-extension-ctx-skills-and-context-api](26-extension-ctx-skills-and-context-api/) | omp 전용 `ctx` API: 스킬 숨기기, `invokeTool` 위임, 토큰 분석, 원본을 지우지 않는 컨텍스트 축약 | ★★★ |
| **OMP-27** | [27-extension-branch-format-and-events](27-extension-branch-format-and-events/) | 보호 브랜치 가드, Python·JSON 문법 검사, `pi.events`로 분리한 감사 로그 | ★★☆ |
| **OMP-28** | [28-extension-danger-rules-and-testing](28-extension-danger-rules-and-testing/) | 위험 명령 9종 규칙 엔진과 단위 테스트 204건, `--guard-mode audit\|enforce`, 확장 로딩 경계 | ★★☆ |
| **OMP-30** | [30-subagents-task-parallel-and-custom](30-subagents-task-parallel-and-custom/) | `task` 도구로 서브에이전트 두 개를 병렬 실행하고 에이전트별 모델 지정 | ★★★ |
| **OMP-31** | [31-worktree-isolation-and-git-guard](31-worktree-isolation-and-git-guard/) | `omp worktree` 수명주기와 `bash.gitGuard`의 메인 체크아웃·워크트리별 동작 | ★★☆ |
| **OMP-32** | [32-plugin-dir-and-marketplace-layout](32-plugin-dir-and-marketplace-layout/) | `--plugin-dir` 로컬 플러그인 구조와 `--trusted-extension` 허용 목록 | ★★☆ |

---

## 6. 보안 · 자동화 · 종합 (6개)

가이드: [5. 보안·문제 해결](../../docs/omp/guide/05-security-and-troubleshooting.md)

| ID | 폴더 | 무엇을 확인하나 | 난이도 |
|---|---|---|---|
| **OMP-09** | [09-headless-output-schema](09-headless-output-schema/) | `--output-schema` strict 모드로 결과 형식 강제, 위반 시 exit 4 | ★★☆ |
| **OMP-10** | [10-combined-engineering](10-combined-engineering/) | 설정·TTSR·스킬·MCP·확장을 한 저장소에 묶은 팀 셋업 | ★★★ |
| **OMP-22** | [22-bash-and-tool-interceptors](22-bash-and-tool-interceptors/) | 설정만으로 켜는 가드 4종: `bashInterceptor`, `bash.gitGuard`, `tools.restrictedFolders`, `toolInterceptor` | ★★☆ |
| **OMP-29** | [29-rpc-mode-protocol-and-automation](29-rpc-mode-protocol-and-automation/) | `--mode rpc` 양방향 JSONL 프로토콜과 재사용 가능한 Python 클라이언트 | ★★★ |
| **OMP-33** | [33-combined-three-ways-comparison](33-combined-three-ways-comparison/) | 같은 릴리스 감사를 스킬·MCP·확장·`eval` 네 방식으로 만들어 도구 수·바이트·턴 수 비교 | ★★★ |
| **OMP-34** | [34-combined-ci-pr-audit-platform](34-combined-ci-pr-audit-platform/) | CI/PR 감사 파이프라인: 정적 검사 → 가드가 걸린 세션 → 스키마 판정 → HTML 보고서 | ★★★ |

---

## pi 예제와 짝지어 보기

omp는 pi에서 갈라져 나왔기 때문에 확장 API와 세션 형식이 비슷합니다. 같은 주제를 두 하네스에서 비교하려면 아래 표를 보세요.

| 주제 | pi (`1.11.0`) | omp (`19.8.11`) | 달라지는 점 |
|---|---|---|---|
| 설정 계층 | `PI-01`, `PI-15` | `OMP-01`, `OMP-15` | JSON 설정 + Project Trust ↔ YAML 설정 + `--config` 오버레이 + 프로필 |
| 모델 라우팅 | `PI-16` | `OMP-16` | 확장으로 만드는 가상 모델 ↔ 내장 역할·프리셋·prewalk |
| 세션 분기·내보내기 | `PI-14` | `OMP-19` | `--fork`/`--export` ↔ 여기에 `checkpoint`와 머신 간 `pack`/`unpack` 추가 |
| 도메인 스킬 | `PI-04`, `PI-18` | `OMP-05`, `OMP-23` | `disable-model-invocation` ↔ `skills.manualSkills` 등 설정으로 관리 |
| MCP 노출 줄이기 | `PI-05`, `PI-22` | `OMP-07`, `OMP-24` | 4종 `exposure`와 `codemode` ↔ `tools.commands` 명령 카탈로그와 `--only-mcp` |
| 위험 명령 가드 | `PI-07`, `PI-28` | `OMP-08`, `OMP-22`, `OMP-28` | 확장으로 직접 작성 ↔ 설정만으로 켜는 가드도 제공 |
| 컨텍스트 축약 | `PI-26` | `OMP-26` | `context` 훅은 같고, omp는 `ctx.hideSkill`·`getContextBreakdown` 추가 |
| 서브에이전트 | `PI-32` | `OMP-06`, `OMP-30`, `OMP-31` | 확장으로 만드는 워커 풀 ↔ 내장 `task` 도구와 워크트리 격리 |
| RPC 자동화 | `PI-31` | `OMP-29` | 완료 신호가 `agent_settled` ↔ `session_settled` |
| 방식 비교·종합 | `PI-33`, `PI-34` | `OMP-33`, `OMP-34` | 같은 과제를 각 하네스의 도구로 구현 |

---

문제가 생기면 [5. 보안과 문제 해결](../../docs/omp/guide/05-security-and-troubleshooting.md)의 증상별 표를 먼저 확인하세요.
