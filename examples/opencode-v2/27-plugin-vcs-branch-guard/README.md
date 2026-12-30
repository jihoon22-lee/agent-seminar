# V2-27: `ctx.vcs` 네이티브 API 기반 상태형 브랜치 가드

- **난이도**: ★★★ · **모델**: 불필요 · **기준**: `opencode v2.6.7` · **v1 대응**: P10(`p10-branch-guard`)

## 목적

v1(P10)에서는 플러그인이 직접 `child_process`로 `git symbolic-ref`를 호출해 현재 브랜치를 알아내야 했습니다.
OpenCode v2에서는 플러그인 컨텍스트에 **`ctx.vcs`** 네임스페이스가 기본 내장되어 있어, 셸 서브프로세스 없이도 현재 VCS 공급자·브랜치·작업 트리 상태·diff를 구조화된 객체로 조회할 수 있습니다.

이 예제는 `ctx.tool.hook("execute.before")` 안에서 `ctx.vcs`를 조회해 다음 정책을 강제합니다.

1. 보호 브랜치(`main`/`master`, 환경변수 `VCS_GUARD_PROTECTED`로 확장 가능)에서는 **`write`, `edit`, `git commit`, `git push`를 차단**하고, `git switch -c feature/<작업명>` 대안을 모델에게 안내합니다.
2. 보호 브랜치에서도 **`read` 같은 읽기 전용 도구는 허용**합니다.
3. `feature/*` 브랜치로 전환하면 **`write`, `edit`, `git commit`을 허용**하되, `git push origin HEAD:main`처럼 보호 브랜치를 목적지로 지정한 푸시는 여전히 차단합니다.
4. git 저장소가 아니거나 detached HEAD 상태에서는 **fail-open**으로 에이전트 작업을 막지 않습니다.

## v1 대비 변화와 핵심 개념

| 항목 | opencode v1 (P10) | opencode v2 (`v2.6.7`) |
|---|---|---|
| 브랜치 조회 방식 | `execFileSync("git", ["symbolic-ref", ...])` 직접 실행 | `await ctx.vcs.get()` 네이티브 API 호출 |
| 브랜치 목록 / 상태 / diff | 각각 별도 `git` 명령 파싱 필요 | `ctx.vcs.branch.list()`, `ctx.vcs.status()`, `ctx.vcs.diff({ mode: "working" \| "branch" })` |
| 대상 도구 이름 | `bash`, `write`, `edit` (`args.filePath`) | `shell`, `write`, `edit` (`input.path`, `oldString`/`newString`) |
| 플러그인 패키징 | `@opencode-ai/plugin` npm 설치 필요 | 내장 `@opencode/plugin` (`Plugin.define`) — 무설치·즉시 기동 |

### `opencode v2.6.7`에서 실증한 `ctx.vcs` 반환 형태

- `await ctx.vcs.get()` → `{ location: { directory }, data: { provider: "git", branch: { current: "main", default: "main" } } }`
- `await ctx.vcs.branch.list()` → `{ location, data: ["feature/add-metrics", "main"] }`
- `await ctx.vcs.status()` → `{ location, data: [{ file, additions, deletions, status }, ...] }`
- `await ctx.vcs.diff({ mode: "working" })` → `{ location, data: [{ file, patch, additions, deletions, status }, ...] }` (`mode` 필수: `"working"` 또는 `"branch"`)

## 파일 구성

```text
27-plugin-vcs-branch-guard/
├── README.md                                  # 이 문서
├── .opencode/plugins/vcs-branch-guard.ts      # ctx.vcs + execute.before 브랜치 보호 플러그인
└── check.py                                   # 격리 임시 git 저장소(main / feature/* / non-git) 검증
```

## 실행 방법

```bash
cd examples/opencode-v2/27-plugin-vcs-branch-guard
python3 check.py
```

임시 git 저장소에서 직접 대화형으로 시험해 보려면 복사본에서 실행하세요:

```bash
rm -rf /tmp/v2-vcs-demo && cp -r . /tmp/v2-vcs-demo && cd /tmp/v2-vcs-demo
git init -b main && git config user.name demo && git config user.email demo@example.invalid
git add . && git commit -m "init"
opencode run --standalone --auto "hello.txt 파일을 만들어 줘"
```

## 기대 결과

`python3 check.py` 실행 결과:

```text
[PASS] main 브랜치 시나리오 opencode run 정상 종료
[PASS] main 브랜치에서도 read 도구는 정상 허용됨
[PASS] main 브랜치에서 write가 차단되고 blocked.txt 파일이 생성되지 않음
[PASS] main 브랜치에서 edit와 git push가 차단되고 app.txt 내용이 변경되지 않음
[PASS] feature 브랜치 시나리오 opencode run 정상 종료
[PASS] feature/add-metrics 브랜치에서는 write와 edit가 모두 허용되어 디스크에 반영됨
[PASS] feature/add-metrics 브랜치에서 git commit이 성공해 커밋 히스토리가 main과 분리됨
[PASS] feature 브랜치에서도 보호 브랜치(main)를 목적지로 지정한 git push origin HEAD:main은 차단됨
[PASS] ctx.vcs 텔레메트리가 provider='git', branchList(main+feature), statusCount/diffWorkingCount를 정확히 기록
[PASS] git 저장소가 아닌 폴더에서는 fail-open으로 write를 허용하고 non-git-or-detached 기록
== 10 checks, 0 failed, 0 warnings
```

## 실전 함정과 주의사항

1. **`setup()` 초반의 `ctx.vcs.get()`은 빈 `{ branch: {} }`를 반환할 수 있습니다**:
   v2.6.7은 플러그인 `setup()` 시점에 VCS 워처가 아직 비동기 초기화 중일 수 있어 `data.branch`가 `{}`로 반환되는 경우가 관찰되었습니다. 반면 `execute.before` 훅 시점에는 `data.provider`와 `data.branch.current`가 정상 채워집니다. **브랜치 판정은 반드시 `setup()`에서 캐시하지 말고 도구 실행 훅 시점에 실시간 호출하세요.**
2. **`ctx.vcs.base()`는 업스트림이 없는 로컬 피처 브랜치에서 예외를 던집니다**:
   리모트/리뷰 베이스가 설정되지 않은 로컬 저장소의 피처 브랜치에서 `ctx.vcs.base()`를 호출하면 `Vcs.DiffError: Choose a review base`로 실패합니다. 보호 가드에서는 `ctx.vcs.get()`과 `ctx.vcs.branch.list()`를 사용하고, 보조 VCS 호출은 항상 `try/catch`로 감싸세요.
3. **`ctx.vcs.diff()`는 `{ mode }` 인자가 필수입니다**:
   인자 없이 `ctx.vcs.diff()`를 부르면 `SchemaError(Missing key at ["mode"])`가 발생합니다. 반드시 `{ mode: "working" }` 또는 `{ mode: "branch" }`를 전달해야 합니다.
4. **같은 턴 내부에서 `git checkout -b` 직후의 미세한 지연**:
   v2는 `.git/HEAD` 파일 감시를 통해 `ctx.vcs.get()`을 갱신합니다. 한 셸 명령에서 브랜치를 바꾼 직후 `execute.after`에는 이전 브랜치가 보일 수 있지만, 다음 도구 호출의 `execute.before` 시점에는 새 브랜치로 갱신됩니다.
