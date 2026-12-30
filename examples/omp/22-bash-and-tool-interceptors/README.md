# OMP-22: 확장 코드 없는 선언적 가드레일 — `bashInterceptor`, `bash.gitGuard`, `tools.restrictedFolders`, `toolInterceptor`

- **난이도**: ★★☆ · **모델**: 불필요(자동 검증은 `OmpSandbox` + `FakeLLM` + 임시 git 저장소) · **기준**: omp/19.8.11

## 무엇을 보여 주나

TypeScript 확장(`-e`)을 한 줄도 작성하지 않고, OMP `config.yml` 설정만으로 프로덕션급 도구 보안 가드레일 4종을 즉시 활성화할 수 있습니다.

| 선언적 가드레일 | 설정 키 | 방어 대상 및 동작 |
| --- | --- | --- |
| **Bash 전용 도구 유도** | `bashInterceptor.enabled` / `bashInterceptor.patterns` | `cat`/`head`/`tail` → `read`, `grep`/`rg` → `grep`, `find` → `glob`, `sed -i` → `edit`로 유도 차단 + 커스텀 정규식 추가 |
| **공유 Git 체크아웃 보호** | `bash.gitGuard: true` | 메인 체크아웃에서 `git reset --hard`, `git stash`, `git commit --amend`, `rebase`/`merge` 등 파괴·이동 명령 거부 (`git status`/`git log` 허용) |
| **민감 폴더 강제 승인** | `tools.restrictedFolders` | `tools.approvalMode: yolo`에서도 지정 폴더 하위 `read`/`write`/`edit`/`grep` 등 경로를 받는 도구에 명시적 승인 강제 (비대화형 헤드리스 모드에서는 자동 거부) |
| **범용 도구 인터셉터** | `toolInterceptor.enabled` / `toolInterceptor.rules` | 지정 도구(`bash`, `write`, `eval` 등)의 인자가 정규식 `pattern`에 일치하면 실행 전 정책 오류 반환 |

## 파일 구성

```text
22-bash-and-tool-interceptors/
├── README.md                              이 문서
├── check.py                               4종 가드레일 + 대조군 10항목 자동 검증 (임시 git repo는 sb.root에만 생성)
└── configs/
    ├── bash-interceptor-default.yml       기본 내장 bashInterceptor 활성화
    ├── bash-interceptor-custom.yml        커스텀 curl|bash & cat 차단 패턴
    ├── git-guard.yml                      bash.gitGuard: true
    └── tool-interceptor.yml               bash/write 선언적 toolInterceptor.rules
```

## 따라 하기

```bash
cd examples/omp/22-bash-and-tool-interceptors

# 1. --config 오버레이로 설정 병합 결과 미리 확인
omp config list --json \
  --config configs/bash-interceptor-default.yml \
  --config configs/git-guard.yml \
  --config configs/tool-interceptor.yml

# 2. 실제 세션에 가드레일 오버레이 적용 예시
omp --config configs/bash-interceptor-default.yml --config configs/git-guard.yml

# 3. 전체 10개 항목 자동 검증 (임시 git 저장소와 비밀 폴더는 /tmp 샌드박스에 생성 후 자동 삭제)
python3 check.py
```

## 핵심 포인트 & 주의 사항

1. **배열은 전역 `config.yml`에서만 대체됩니다 (`omp 19.8.11`)**: `bashInterceptor.patterns`나 `toolInterceptor.rules`를 프로젝트 `.omp/config.yml`이나 `--config <overlay.yml>`로 전달하면 커스텀 항목이 기본 내장 패턴 **앞에 병합(prepend)** 되어 우선 평가되면서 기본 규칙(`grep` 차단 등)도 그대로 유지됩니다. 반면 전역 `~/.omp/agent/config.yml`에 직접 배열을 쓰면 기본 배열을 **대체(replace)** 하므로, 기본 보호를 유지하려면 필요한 기본 항목을 함께 적거나 프로젝트 설정·`--config` 오버레이를 사용하세요.
2. **`bash.gitGuard`의 메인 체크아웃 vs 연결 워크트리 구분**: `bash.gitGuard: true`는 여러 세션이 공유할 수 있는 메인 체크아웃에서 파괴적 명령을 차단합니다. 독립된 연결 워크트리(`git worktree add`)에서는 변경 사항을 안전하게 보존한 뒤 작업을 허용하도록 설계되어 있습니다.
3. **`tools.restrictedFolders`는 `yolo` 모드보다 우선합니다**: 자동 승인을 켜 둔 CI/헤드리스 환경(`omp -p`)에서 `restrictedFolders`에 속한 경로를 `read`/`write`하면 *"requires approval but no interactive UI available"* 오류로 안전하게 차단되어 파일 내용 유출과 변조를 모두 막습니다. 단, `bash`는 명령 문자열을 해석하지 않고 실행 디렉터리(cwd)로만 판정하므로, 폴더 밖에서 `cat /vault/secret`을 실행하면 걸리지 않습니다. 셸까지 막으려면 `tools.approval.bash`와 `tools.approval.eval`을 함께 `prompt`나 `deny`로 두세요. `bash`만 막으면 `eval` 셀의 `subprocess`로 셸 명령을 실행할 수 있습니다.
4. **`toolInterceptor.rules`의 `question` 생략 시 동작**: `question`을 생략하고 `tools` + `pattern` + `message`만 선언하면 별도 Judge 모델 호출 없이 순수 정규식으로 즉시 결정적 차단을 수행합니다.
