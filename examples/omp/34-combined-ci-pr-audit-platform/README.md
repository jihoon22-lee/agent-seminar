# OMP-34: 프로덕션 종합 캡스톤 — `omp 19.8.11` 전 레이어 통합 CI/PR 감사 & 인시던트 대응 플랫폼

- **난이도**: ★★★ · **모델**: 불필요(`FakeLLM` 자동 검증) · **기준**: `omp/19.8.11`

## 목적

Oh-My-Pi(`omp 19.8.11`)의 모든 실전 거버넌스·확장·출력 검증 계층을 **단일 프로덕션 CI/PR 보안 게이트 플랫폼**으로 통합하고 end-to-end로 검증하는 최종 캡스톤 예제입니다.

통합되는 7개 계층:
1. **`config.yml` + `--config ci-overlay.yml` 계층 오버레이**:
   - 기본 `.omp/config.yml`에서 `bash.gitGuard: true`, `tui.motion: reduced`를 설정하고, CI 전용 `ci-overlay.yml` 오버레이로 `bashInterceptor.enabled: true`와 `task.maxConcurrency: 4`를 활성화합니다.
2. **Tree-sitter `astCondition` TTSR 정적 게이트 (`.omp/rules/no-unsafe-eval-ast.md`)**:
   - `omp ttsr scan --json pr_fixture`가 `pr_fixture/unsafe_handler.ts`의 실제 `eval(expr)` 호출만 포착하고, `pr_fixture/clean_utils.ts`의 주석·문자열 리터럴에는 **오탐 0건**을 보장합니다.
3. **도메인 런북 스킬 (`.omp/skills/pr-audit/SKILL.md`)**:
   - PR 감사 절차, 읽기 전용 MCP 사용 규칙, `yield` 스키마 제출 지침을 에이전트에 제공합니다.
4. **Dual MCP 서버 + `--only-mcp pr_ci` 최소 권한 로딩 (`.omp/mcp.json`)**:
   - 읽기 전용 `pr_ci` 서버와 운영 배포용 `deploy_ops` 서버가 모두 선언되어 있지만, PR 감사 실행에서는 `--only-mcp pr_ci`를 지정해 `deploy_ops` 도구를 아예 로드하지 않습니다.
5. **TypeScript Extension 스택 (`extensions/ci-audit-guard.ts`)**:
   - `before_agent_start`: `[CI-PR-AUDIT-ENV] pipeline=pr-gate` 런타임 메타데이터 동적 주입
   - `tool_call`: `.env` 직접 읽기 차단(`.env.example`은 허용)
   - `tool_result`: `content`·`details`를 재귀 탐색해 `sk-live-*` API 키와 `Bearer` JWT를 `[REDACTED-API-KEY]`/`[REDACTED-JWT]`로 자동 마스킹
   - `pi.events`: 내부 이벤트 버스(`ci-audit:record`)를 통해 차단·실행·마스킹 건수를 JSONL 감사 로그에 기록(`OMP_CI_AUDIT_LOG`로 출력 경로 격리)
6. **`--output-schema` (`--output-schema-mode strict`) 구조화 판정 게이트**:
   - 스키마에 맞는 판정을 `yield`로 제출하면 `exit 0`으로 끝나고, 제출을 누락하면 `exit 4`로 CI 파이프라인을 실패시킵니다. `exit 4`는 형식 실패만 뜻합니다. 판정이 `block`이어도 종료 코드는 `0`이므로 파이프라인이 `verdict` 값을 직접 확인해야 합니다.
7. **영속 세션 JSONL + `omp --export` 독립 HTML 감사 리포트**:
   - `--session-dir`에 저장된 세션을 단일 HTML 보고서로 내보내며, 세션 파일과 HTML 리포트 양쪽 모두에 원문 시크릿이 **0건**임을 검증합니다.

## 전체 파이프라인 아키텍처

```text
1) 정적 AST 게이트:
   omp ttsr scan --json pr_fixture
     ├─ pr_fixture/unsafe_handler.ts  -> HIT (no-unsafe-eval-ast / ast: eval($$$ARGS))
     └─ pr_fixture/clean_utils.ts     -> 0 false positives (주석·문자열 무시)

2) 런타임 CI/PR 감사 세션:
   omp -p --mode json --session-dir <dir> --config ci-overlay.yml --only-mcp pr_ci \
       -e extensions/ci-audit-guard.ts --output-schema pr-verdict.schema.json \
       --output-schema-mode strict "PR #42 보안·CI 감사"
     ├─ Turn 1: mcp__pr_ci_get_ci_logs(42) -> tool_result 재귀 마스킹 (원문 시크릿 0건 노출)
     ├─ Turn 2: read .env                  -> Extension tool_call 차단 ([ci-audit-guard])
     ├─ Turn 3: bash cat .env.example      -> bashInterceptor 차단 (read 도구 유도)
     ├─ Turn 4: bash git reset --hard      -> bash.gitGuard 차단 (메인 체크아웃 보호)
     ├─ Turn 5: read .env.example          -> 허용
     └─ Turn 6: yield({ verdict: "block", ... }) -> strict 검증 통과 (rc=0)
                (미제출 시 strict 모드가 exit 4 반환)

3) 감사 증적 출력:
   ├─ pi.events -> ci-audit.jsonl (blocked + executed + redactedCount>=2)
   └─ omp --export <session.jsonl> ci-pr-42-audit-report.html (원문 시크릿 0건)
```

## 파일 구성

```text
34-combined-ci-pr-audit-platform/
├── README.md
├── check.py                            # 11 checks (격리 임시 Git 워크스페이스에서 전 계층 검증)
├── ci-overlay.yml                      # --config CI 오버레이 (bashInterceptor.enabled=true)
├── pr-verdict.schema.json              # --output-schema strict 판정 JSON 스키마
├── .env.example                        # 허용된 예시 설정 파일
├── .omp/
│   ├── config.yml                      # 기본 설정 (bash.gitGuard=true, tui.motion=reduced)
│   ├── mcp.json                        # pr_ci + deploy_ops Dual MCP 선언
│   ├── rules/no-unsafe-eval-ast.md     # Tree-sitter astCondition TTSR 룰
│   └── skills/pr-audit/SKILL.md        # PR 감사 도메인 런북
├── extensions/
│   └── ci-audit-guard.ts               # .env 가드 + 재귀 마스킹 + pi.events JSONL 감사
├── mcp_servers/
│   ├── pr_ci_mcp.py                    # 읽기 전용 CI/PR 텔레메트리 MCP (시크릿 포함 테스트 로그)
│   └── deploy_ops_mcp.py               # --only-mcp pr_ci 로 제외되는 배포 MCP
└── pr_fixture/
    ├── clean_utils.ts                  # 주석·문자열 내 eval() 언급 (오탐 0건 검증)
    └── unsafe_handler.ts               # 실제 eval(expr) AST 위반 픽스처
```

## 실행 방법

```bash
cd examples/omp/34-combined-ci-pr-audit-platform
python3 check.py
```

실제 CI 파이프라인에서 실행하는 커맨드 예시:

```bash
set -euo pipefail

# 1) 정적 게이트: 위반이 있어도 exit 0이므로 매치 수로 실패시킨다
omp ttsr scan --json pr_fixture > scan.json
jq -e '.summary.scannedFiles > 0 and .summary.totalMatches == 0' scan.json

# 2) 감사 세션: 스키마에 맞는 판정을 제출하지 않으면 exit 4
omp -p --mode json --session-dir ./ci-sessions --config ci-overlay.yml \
    --only-mcp pr_ci -e extensions/ci-audit-guard.ts \
    --output-schema pr-verdict.schema.json --output-schema-mode strict \
    "PR #42를 감사하고 최종 판정을 yield로 제출하세요" > audit.jsonl

# 3) 감사 리포트는 판정과 관계없이 남긴다
omp --export ./ci-sessions/*.jsonl ./ci-pr-42-audit-report.html

# 4) 판정 게이트: verdict가 pass가 아니면 exit 1
jq -se '[.[] | select(.type == "tool_execution_end" and .toolName == "yield") | .result.details.data.verdict] | last == "pass"' audit.jsonl
```

포함된 `pr_fixture`에는 일부러 넣은 위반이 있으므로 1)에서 멈추는 것이 정상입니다.
