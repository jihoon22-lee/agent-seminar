# OMP-31: `omp worktree` 격리 라이프사이클과 `bash.gitGuard` 워크스페이스 보호

- **난이도**: ★★☆ · **모델**: 불필요(`FakeLLM` 자동 검증) · **기준**: `omp/19.8.11`

## 목적

여러 에이전트나 병렬 서브에이전트가 같은 Git 저장소에서 동시에 작업할 때 발생하는 작업 트리 파괴를 방지하기 위한 `omp 19.8.11`의 두 가지 안전 장치 — **`omp worktree` CLI 관리 체계**와 **`bash.gitGuard: true`** — 의 정확한 동작 계약을 검증합니다.

## 핵심 동작 계약 (`omp 19.8.11`)

1. **`omp worktree` 관리 CLI (`OMP_WORKTREE_DIR` / `worktree.base`)**:
   - `omp worktree add -b <branch> <path> -C <repo>`: 새 브랜치를 체크아웃한 연동 워크트리 생성
   - `omp worktree add --detach <path> HEAD -C <repo>`: 코드 리뷰·검증용 detached HEAD 워크트리 생성
   - `omp worktree list --json`: 관리 베이스(`worktree.base` 또는 `OMP_WORKTREE_DIR`, 미설정 시 `~/.omp/wt`) 아래 모든 워크트리와 `parentRepo`·`branch` 메타데이터 조회
   - `omp worktree clear --dry-run --json`: 활성 워크트리는 보존(`{"removed":0,"kept":2}`), `--all --dry-run --json`을 붙이면 전체 정리 예정 목록(`wouldRemove`)을 파일시스템 변경 없이 미리보기
2. **`bash.gitGuard: true` 의 이원 보호 모델**:
   - **공유 메인 체크아웃**: 다른 세션이 동시에 사용 중일 수 있으므로 파괴적 Git 명령(`git reset --hard`, `git stash`, `git checkout`/`switch`/`restore`, `git clean -f`, `git rebase`/`merge`, `git commit --amend`)을 **즉시 차단**합니다. 읽기 전용 조회(`git status`, `git stash list`, `git diff` 등)는 허용합니다.
   - **격리된 연동 워크트리(`linked worktree`)**: 해당 작업 전용 체크아웃이므로 `git reset --hard` 실행을 허용하되, **실행 직전 미커밋 변경분을 `refs/omp/discarded`에 자동 스냅샷 저장**(`git stash apply --index <sha>`로 복구 가능)해 실수로 인한 코드 유실까지 방지합니다.
3. **병렬 서브에이전트 격리 설정 (`.omp/config.yml`)**:
   - `task.isolation.enabled: true`, `task.isolation.merge: patch`, `task.isolation.apply: true`로 `task` 도구의 `isolated: true` 워크트리 격리 모드를 활성화할 수 있습니다.

## 동작 비교표

| 명령 (`bash` 도구) | 공유 메인 체크아웃 (`bash.gitGuard: true`) | 연동 워크트리 (`omp worktree add ...`) |
|---|---|---|
| `git reset --hard` | **차단** (`git reset is blocked`), 변경 보존 | **허용 + 자동 백업** (`refs/omp/discarded` 저장 후 리셋) |
| `git stash` | **차단** (`git stash is blocked`) | 허용 (전용 워크트리) |
| `git status --short` | **허용** | **허용** |

## 파일 구성

```text
31-worktree-isolation-and-git-guard/
├── README.md
├── check.py          # 격리 임시 Git 저장소에서 worktree CLI + gitGuard 10종 검증
└── .omp/
    └── config.yml    # bash.gitGuard: true, task.isolation.*, worktree.*
```

## 실행 방법

```bash
cd examples/omp/31-worktree-isolation-and-git-guard
python3 check.py
```

실제 프로젝트에서 워크트리를 직접 다루는 명령 예시:

```bash
omp worktree add -b feat/wt-demo ~/.omp/wt/feat-demo -C .
omp worktree add --detach ~/.omp/wt/review HEAD -C .
omp worktree list --json
omp worktree clear --dry-run --json
```

## 실전 주의사항

1. **`worktree.base` 경로 규칙**:
   `worktree.base`는 반드시 절대 경로 또는 `~/` 상대 경로여야 하며 일반 상대 경로는 무시됩니다. CI나 테스트에서는 `OMP_WORKTREE_DIR` 환경 변수로 `worktree.base`를 최우선 재정의할 수 있습니다.
2. **CoW 클론 폴백**:
   `worktree.clone: true`(기본값)일 때 파일시스템이 `FICLONE`을 지원하지 않으면 OMP가 경고를 출력하고 표준 `git worktree add` 체크아웃으로 안전하게 폴백합니다.
