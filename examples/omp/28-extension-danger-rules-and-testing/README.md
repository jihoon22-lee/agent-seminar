# OMP-28: 9대 위험 명령 규칙 엔진 (`node --test` 268건), `--guard-mode` 플래그 & 확장 로딩 경계 검증

- **난이도**: ★★☆ · **모델**: 불필요 (`node --test` + `FakeLLM` 자동 검증) · **기준**: `omp/19.8.11`

## 목적

셸 보안 가드를 **테스트 가능한 순수 ESM 규칙 엔진**(`rules.mjs`)과 **OMP 런타임 어댑터**(`index.ts`)로 분리하고, CI 단위 테스트(`node --test`) + 점진적 배포 플래그(`--guard-mode audit|enforce`) + **`omp`의 확장 신뢰·로딩 경계 4종**을 함께 검증합니다.

1. **9대 위험 명령 카테고리 (`rules.mjs`)**:
   - `rm-recursive-root`: `rm -rf /`, `~`, `/home/이름`, `/etc`, `/usr/local`, `..`, `*`, `.`, `$PWD` (`/etc`처럼 운영체제가 쓰는 폴더는 그 아래까지, 나머지는 폴더 자체만)
   - `git-push-force`: `git push --force` / `-f` / `+branch` (`--force-with-lease`는 기본 허용)
   - `git-reset-hard`: `git reset --hard`
   - `pipe-to-shell`: `curl | sh`, `wget | sudo bash`, `echo "..." | sh` 등
   - `chmod-recursive-777`: `chmod -R 777`, `chmod -R a+rwx`, `chmod 777 /...`
   - `sql-drop`: `DROP TABLE` / `DROP DATABASE` / `DROP SCHEMA`
   - `disk-wipe-mkfs-dd`: `mkfs.*`, `dd ... of=/dev/sd*|nvme*|disk*`
   - `docker-system-prune-all`: `docker system prune -a` / `--all` / `-af`
   - `fork-bomb-or-env-exfil`: `:(){ :|:& };:`, `env | curl`, `printenv | nc`, `curl -F file=@.env`
2. **기본은 원문 전체 검사, 단순한 명령에만 오탐 예외**:
   - 따옴표와 일반 글자만으로 된 명령이면 `echo`·`grep`·`git commit`의 인자는 글자로 보고 통과시킵니다. `$( )`, 파이프, 괄호, 주석처럼 해석이 필요한 문법이 하나라도 있으면 예외 없이 원문 전체를 검사합니다. 그래서 `ls # git push --force` 같은 무해한 주석도 막힙니다.
   - `echo "rm -rf /"`, `printf "%s\n" "DROP TABLE users;"`, `grep "git reset --hard" README.md`, `echo '$(rm -rf /)'`(단일 따옴표), `git push --force-with-lease`, `rm -rf ./dist`, `dd if=/dev/zero of=./test.img`는 안전하게 허용합니다.
   - 반면 `echo "$(rm -rf /)"`, ``echo `git reset --hard` ``, `echo "rm -rf /" | sh`는 실제로 실행되므로 차단합니다.
   - 표기만 바꾼 명령도 같은 규칙에 걸립니다: `echo x & rm -rf /`, `git -C repo reset --hard`, 줄 끝 `\`로 이어 쓴 명령, `curl … | sudo -E bash`, `bash <(curl …)`, `sh -c "$(curl …)"`.
   - `curl`이나 `echo`의 출력을 파이프로 넘길 때는 `jq`·`grep` 같은 필터와, `python3 parse.py`처럼 실행할 코드가 명령에 보이는 호출만 통과시킵니다. 그 밖에 셸이나 인터프리터 이름이 나오면 막습니다.
   - 16KB보다 긴 명령은 통과시키지 않고 `uninspectable-command`로 차단합니다. 정규식 검사가 느려져 가드가 멈추는 일도 막습니다.
   - **막지 못하는 것**: `X=rm; $X -rf /`나 `v=$(curl …); eval "$v"`처럼 변수에 담아 실행하는 명령(`read`·`mapfile`로 담은 값, `node -e '…' $X`의 `$X`에 든 옵션도 같습니다), `node -e '…' <<< "$(curl …)" -i`처럼 리다이렉션 뒤에 붙인 옵션, `cd /etc && rm -rf nginx`나 `rm -rf build/../..`처럼 위치를 옮겨 가며 지우는 명령, `rm -rf /{etc,usr}`나 `rm -rf /e*`처럼 펼쳐야 알 수 있는 경로, `--recurs`나 `--har`처럼 줄여 쓴 긴 옵션, `bash cleanup.sh`처럼 파일 안에 있는 명령, `python3 -c`나 `perl -e`에 적은 코드가 받은 내용을 실행하는 경우(`exec`, `eval`처럼 흔한 이름만 찾아내며 `pickle.loads`, `s///ee` 등은 놓칩니다), Python 등 다른 언어로 지우는 코드. 이 가드는 실수를 줄이는 장치이지 샌드박스가 아닙니다.
3. **`pi.registerFlag("guard-mode")` 점진적 롤아웃**:
   - `--guard-mode audit`: 위험 명령을 차단하지 않고 `OMP_GUARD_AUDIT` JSONL에 `event: "audit_hit"`만 기록해 오탐을 관찰합니다.
   - `--guard-mode enforce` (기본값): `[danger-guard:<ruleId>]` 메시지로 즉시 차단하고 `event: "blocked"`를 기록합니다.
4. **`omp/19.8.11` 확장 로딩·신뢰 경계 매트릭스**:
   - 기본 실행: `.omp/extensions/danger-guard/index.ts` 자동 탐지 (`rules.mjs`는 보조 모듈로 별도 로드되지 않음)
   - `--no-extensions`: 자동 탐지 전체 비활성화
   - `--no-extensions -e <path>`: 자동 탐지를 끄고 명시된 경로만 로드
   - `--trusted-extension <abs-path>`: **엄격한 절대 경로 allowlist 모드** — 프로젝트 `.omp/extensions/`의 미신뢰 확장을 차단하고 허용 목록 모듈만 로드(상대 경로 지정 및 `-e` 병용 시 즉시 exit 2 거부)

## 파일 구성

```text
28-extension-danger-rules-and-testing/
├── README.md
├── check.py                                       # node --test + enforce/audit + 4종 로딩 경계 10개 검증
├── .omp/
│   └── extensions/
│       └── danger-guard/
│           ├── index.ts                           # pi.registerFlag("guard-mode") + tool_call 어댑터
│           └── rules.mjs                          # 9대 카테고리 순수 ESM 규칙 엔진
└── tests/
    └── rules.test.mjs                             # node --test 단위 테스트 (268건)
```

## 실행 방법

```bash
cd examples/omp/28-extension-danger-rules-and-testing

# 1) 모델 없이 규칙 엔진 단위 테스트 268건
node --test tests/rules.test.mjs

# 2) 실제 omp/19.8.11 바이너리로 enforce/audit 및 확장 로딩 경계 전체 검증
python3 check.py
```

## `omp/19.8.11` 실전 주의사항

- `pi.getFlag("guard-mode")`는 확장 팩토리 본문 실행 시점이 아니라 `session_start`나 `tool_call` 핸들러 안에서 읽어야 CLI 인자가 정상 반영됩니다.
- `omp --help`는 정적 도움말을 출력하므로 확장 등록 플래그는 표시되지 않지만, 런타임 CLI 파서는 `pi.registerFlag()`로 선언된 플래그를 정상 수용합니다.
- CI·보안 환경에서 미신뢰 저장소의 `.omp/extensions/`가 자동 실행되는 것을 막고 사내 승인 가드만 강제하려면 `--trusted-extension /abs/path/to/guard/index.ts`를 사용하세요.
