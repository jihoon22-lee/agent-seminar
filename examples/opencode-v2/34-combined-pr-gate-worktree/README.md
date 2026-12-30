# V2-34: 프로덕션 CI/PR 게이트 워크플로우 (`--worktree` + 읽기 전용 `pr-reviewer` + VCS 품질 게이트 + `stats --json`)

- **난이도**: ★★★ · **모델**: 불필요(`FakeLLM` + 임시 Git 저장소 자동 검증) · **기준**: `opencode v2.6.7`

## 목적

프로덕션 CI/PR 파이프라인에서 AI 에이전트를 안전하게 투입하기 위한 **5가지 OpenCode v2 핵심 기능**을 하나의 엔드투엔드 워크플로우로 통합한 예제입니다.

1. **`--worktree` Git 격리**: 메인 작업 트리(`main`)를 건드리지 않고 독립된 Git worktree에서 수정·리뷰를 실행합니다.
2. **읽기 전용 `pr-reviewer` 에이전트**: `write`, `edit`, `shell`을 전부 `deny`해 `--auto` 실행에서도 코드 변경이나 임의 명령 실행을 봉쇄합니다.
3. **VCS + 품질 게이트 플러그인 (`pr-gate.ts`)**:
   - 보호 브랜치(`main`/`master`) 직접 수정 차단 (`[pr-gate:protected-branch]`)
   - worktree 안에서도 금지 마커(`TODO(NO-MERGE)`, `DEBUG_SECRET`, `sk-live-...`) 차단 (`[pr-gate:quality-marker]`)
   - 커스텀 도구 `pr_diff_gate` 등록 (`ctx.vcs.status()` + `ctx.vcs.diff({ mode: "working" })` + `ctx.worktree.list({ projectID })`)
4. **리뷰 체크리스트 스킬 (`pr-review-checklist`)**: 점진적 공개로 리뷰 기준과 `[PR-VERDICT: APPROVE|CHANGES_REQUESTED]` 판정 형식을 제공.
5. **사용량 텔레메트리 (`opencode stats --json`)**: 파이프라인 종료 후 세션 수, 토큰, 도구 성공/실패 건수, 모델별 사용량을 JSON으로 수집·검증합니다.

## v1 대비 변화와 핵심 개념

| 항목 | v1 (`1.19.5`) | v2 (`2.6.7`) |
|---|---|---|
| 브랜치 격리 | 사용자가 수동 `git worktree add` 후 이동 | **`opencode run --worktree <이름>`** 한 줄로 격리 세션 자동 생성 |
| VCS 상태 조회 | 플러그인에서 직접 `git diff` 파싱 | **`ctx.vcs.status()`, `ctx.vcs.diff({ mode: "working" })`, `ctx.worktree.list({ projectID })`** 내장 API 제공 |
| 읽기 전용 리뷰어 | 설정/프롬프트 의존 | `.opencode/agents/pr-reviewer.md`에서 `write`/`edit`/`shell` `deny` 선언적 강제 |
| CI 비용·신뢰성 집계 | 로그 수동 파싱 | **`opencode stats --json --project . --all --full`** 으로 도구 성공/실패율·토큰·세션 수 즉시 추출 |

## 파일 구성

```
34-combined-pr-gate-worktree/
├── README.md
├── .gitignore                                         # logs/ 제외해 VCS diff 청결 유지
├── src/
│   └── billing.ts                                     # 리뷰·패치 대상 샘플 모듈
├── .opencode/
│   ├── agents/
│   │   └── pr-reviewer.md                             # write/edit/shell 전면 차단 리뷰 에이전트
│   ├── skills/
│   │   └── pr-review-checklist/
│   │       └── SKILL.md                               # PR 리뷰 체크리스트 및 판정 형식
│   └── plugins/
│       └── pr-gate.ts                                 # 보호 브랜치 가드 + 마커 가드 + pr_diff_gate 도구
└── check.py                                           # 임시 Git repo 기반 10개 통합 검증
```

## 실행 방법

```bash
cd examples/opencode-v2/34-combined-pr-gate-worktree
python3 check.py
```

실제 Git 저장소에서 수동으로 CI/PR 게이트 흐름을 재현할 때는 다음 순서로 실행합니다.

```bash
# 1) worktree 격리 환경에서 수정 실행
opencode --standalone run --worktree pr-fix-1 --auto "src/billing.ts에 세금 계산 함수를 추가하고 pr_diff_gate로 검증해 줘"

# 2) 읽기 전용 pr-reviewer 에이전트로 리뷰 실행
opencode --standalone run --agent pr-reviewer --worktree pr-review-1 --auto "pr-review-checklist 스킬로 PR을 리뷰해 줘"

# 3) 프로젝트 단위 사용량·도구 신뢰성 JSON 텔레메트리 수집
opencode --standalone stats --json --project . --all --full
```

## 기대 결과

`python3 check.py`는 임시 샌드박스 Git 저장소(`main` 브랜치)를 생성해 아래 10개 검증을 모두 `[PASS]`로 통과합니다.

1. `debug agents`에서 `pr-reviewer` 에이전트의 `write`/`edit`/`shell` 전부 `deny` 확인
2. **`main` 보호 게이트**: `main` 브랜치 직접 수정 시 `[pr-gate:protected-branch]`로 차단되고 원본 `src/billing.ts` 유지
3. **`--worktree` 수정 + 품질 마커 게이트**: `TODO(NO-MERGE)` 포함 쓰기는 `[pr-gate:quality-marker]`로 차단, 클린 코드는 허용
4. **`pr_diff_gate` 도구**: `isWorktree=true`, `isProtectedBranch=false`, `changedFiles=["src/billing.ts"]`, `gateVerdict="PASS"` 반환
5. **Git 격리**: `git worktree list`에 2개 이상 worktree가 등록되며 메인 저장소의 `src/billing.ts`는 전혀 변경되지 않음
6. **`pr-reviewer` 리뷰 세션**: `pr-review-checklist` 스킬 로드 + `billing.ts` 읽기 + `cleanDiff=true`/`PASS` 확인 + `--auto`에서도 `write`/`shell` 모두 `error` 차단
7. **`opencode stats --json`**: `sessions >= 3`, `tokens.input/output > 0`, `tools.totals.calls >= 6`, `tools.totals.failed >= 3`, `tools.usage`에 `skill`, `read`, `write`, `pr_diff_gate` 및 `models`에 `fake/echo` 집계 확인

## 실전 함정 및 주의사항 (`opencode v2.6.7` 실측)

1. **`--worktree` 세션은 detached `HEAD` 상태로 체크아웃됩니다.**
   `opencode v2.6.7`에서 `--worktree <이름>`으로 생성된 worktree는 `$XDG_DATA_HOME/opencode/worktree/...` 경로에 **detached HEAD**로 생성됩니다(`git rev-parse --abbrev-ref HEAD` 결과가 `"HEAD"`). 따라서 worktree 안에서 `ctx.vcs.base()`를 호출하면 `Vcs.DiffError: Choose a review base`가 발생합니다. worktree 호환 게이트에서는 `ctx.vcs.status()`와 `ctx.vcs.diff({ mode: "working" })`을 사용하고, worktree 여부는 `.git`이 파일인지 여부(linked worktree)로 판별하세요.
2. **`ctx.vcs.diff()`는 `{ mode: "working" }` 또는 `{ mode: "branch" }` 인자가 필수입니다.**
   인자 없이 `ctx.vcs.diff()`를 호출하면 `SchemaError(Missing key at ["mode"])` 오류가 발생합니다.
3. **`ctx.worktree.list()`는 `{ projectID: ctx.location.project.id }` 인자가 필수입니다.**
   인자 없이 호출하면 `SchemaError(Missing key at ["projectID"])` 오류가 발생합니다.
4. **플러그인 로그 파일이 `git status`를 오염시키지 않도록 `.gitignore`에 추가하세요.**
   `logs/pr-gate.jsonl`이 추적되지 않은 파일로 잡히면 `ctx.vcs.status()`가 `cleanDiff: false`로 오판할 수 있습니다. `.gitignore`에 `logs/`를 등록하고 플러그인에서도 `logs/` 접두사를 필터링하는 이중 방어가 안전합니다.
5. **`--archived`로 실행한 CI 세션도 `opencode stats --json`에 정상 집계됩니다.**
   대화 목록(`opencode session list`)을 어지럽히지 않으려고 `--archived`를 붙여도 `stats --json --project . --all --full`에서는 세션·토큰·도구 실패 건수가 모두 정확히 집계되므로 CI 파이프라인에 적합합니다.
