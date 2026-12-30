# PI-28: 9대 위험 명령 규칙 엔진 (`node --test` 200+ 케이스) & `--guard-mode enforce|audit` CLI 플래그

- **난이도**: ★★☆ · **모델**: 불필요 (`node --test` + `FakeLLM` 자동 검증) · **기준**: `pi 1.11.0`

## 목적

보안 가드 확장을 **테스트 가능한 순수 모듈(`rules.mjs`)** 과 **Pi 런타임 어댑터(`index.ts`)** 로 분리해 설계하고, `pi.registerFlag("guard-mode", ...)`로 배포 단계에 맞춰 **감사 전용(`audit`) → 차단 강제(`enforce`)** 전환이 가능하도록 만든 실전 예제입니다.

1. **9개 위험 명령 카테고리 (`rules.mjs`)**:
   - `rm-recursive-root`: `rm -rf /`, `~`, `/home/이름`, `/etc`, `/usr/local`, `..`, `*`, `.`, `$PWD` (`/etc`처럼 운영체제가 쓰는 폴더는 그 아래까지, 나머지는 폴더 자체만)
   - `git-push-force`: `git push --force` / `-f` / `+branch` (`--force-with-lease`는 기본 허용)
   - `git-reset-hard`: `git reset --hard`
   - `pipe-to-shell`: `curl | sh`, `wget | sudo bash`, `bash <(curl …)`, `sh -c "$(curl …)"`, `curl … | python3 -` 등
   - `chmod-recursive-777`: `chmod -R 777`, `chmod -R a+rwx`, `chmod 777 /...`
   - `sql-drop`: `DROP DATABASE / TABLE / SCHEMA`
   - `disk-wipe-mkfs-dd`: `mkfs.*`, `dd ... of=/dev/sd*|nvme*`
   - `docker-system-prune-all`: `docker system prune -a` / `--all` / `-af`
   - `fork-bomb-or-env-exfil`: `:(){ :|:& };:` 포크 폭탄, `env | curl`, `printenv | nc`, `curl -F file=@.env` 등 환경 변수 유출
2. **단순한 명령에만 주는 오탐 예외**:
   - 기본은 명령 원문 전체를 규칙으로 검사하는 것입니다. 셸 문법을 직접 해석하면 잘못 해석한 만큼 우회로가 생기기 때문입니다.
   - 따옴표와 일반 글자만으로 된 명령이면 `echo`·`grep`·`git commit`·`git log`의 인자는 글자로 보고 통과시킵니다. `$( )`, 파이프, 괄호, 주석처럼 해석이 필요한 문법이 하나라도 있으면 예외 없이 전체를 검사합니다. 그래서 `ls # git push --force` 같은 무해한 주석도 막힙니다.
   - `echo "rm -rf /"`, `printf "%s\n" "DROP TABLE users;"`, `grep "git reset --hard" README.md`, `git push --force-with-lease`, `rm -rf ./dist`, `dd if=/dev/zero of=./test.img` 같은 안전한 명령은 허용합니다.
   - 반면 `echo "$(rm -rf /)"` (명령 치환)이나 `echo "rm -rf /" | sh` (셸 파이프) 같은 우회는 차단합니다.
   - 표기만 바꾼 명령도 같은 규칙에 걸립니다: `echo x & rm -rf /`, `git -C repo reset --hard`, 줄 끝 `\`로 이어 쓴 명령, `curl … | sudo -E bash`.
   - 16KB보다 긴 명령은 검사하지 못하므로 `uninspectable-command`로 차단합니다.
   - **막지 못하는 것**: `X=rm; $X -rf /`나 `v=$(curl …); eval "$v"`처럼 변수에 담아 실행하는 명령, `cd /etc && rm -rf nginx`나 `rm -rf build/../..`처럼 위치를 옮겨 가며 지우는 명령, `rm -rf /{etc,usr}`나 `rm -rf /e*`처럼 펼쳐야 알 수 있는 경로, `--recurs`나 `--har`처럼 줄여 쓴 긴 옵션, `bash cleanup.sh`처럼 파일 안에 있는 명령, `python3 -c`나 `perl -e`에 적은 코드가 받은 내용을 실행하는 경우(`exec`, `eval`처럼 흔한 이름만 찾아냅니다), Python 등 다른 언어로 지우는 코드. 이 가드는 실수를 줄이는 장치이지 샌드박스가 아닙니다.
3. **디렉터리 확장 구조 & `pi.registerFlag()`**:
   - `.pi/extensions/danger-guard/index.ts`를 확장 진입점으로 두어 `rules.mjs`가 별도 확장으로 오인 로드되지 않게 분리합니다.
   - `pi.registerFlag("guard-mode", { type: "string", default: "enforce" })`를 등록해 `pi --help`에도 노출되며, `session_start` 이후 `pi.getFlag("guard-mode")`로 파싱된 CLI 값을 읽습니다.

## 파일 구성

```
28-extension-danger-rules-and-testing/
├── README.md
├── check.py                                       # node --test + --help + enforce/audit 총 10개 검증
├── .pi/
│   └── extensions/
│       └── danger-guard/
│           ├── index.ts                           # pi.registerFlag("guard-mode") + tool_call 가드
│           └── rules.mjs                          # 9개 카테고리 순수 ESM 규칙 엔진
└── tests/
    └── rules.test.mjs                             # node --test 단위 테스트 (차단 176 + 허용 96 + 옵션·한도 7)
```

## 실행 방법

```bash
cd examples/pi/28-extension-danger-rules-and-testing

# 1) 모델 없이 규칙 엔진 200+ 케이스 단위 테스트
node --test tests/rules.test.mjs

# 2) 실제 pi 1.11.0 바이너리로 --help, enforce, audit 모드 전체 검증
python3 check.py

# 3) 수동 실행 시 감사 모드로 먼저 모니터링
PI_GUARD_AUDIT=/tmp/pi-danger.jsonl pi --approve --guard-mode audit
```

## 기대 결과 및 `pi 1.11.0` 주의사항

- `pi.getFlag("guard-mode")`는 확장 팩토리 본문 실행 시점에는 CLI 파싱 전이므로 기본값만 반환합니다. 반드시 `session_start`나 이벤트 핸들러 안에서 읽어야 합니다.
- `--guard-mode enforce`에서는 위험 패턴 5종이 `[danger-guard:<ruleId>]` 오류와 함께 차단되고 `echo "rm -rf /"` 같은 안전 명령은 정상 통과합니다.
- `--guard-mode audit`에서는 명령이 차단되지 않고 실행되며 `PI_GUARD_AUDIT` JSONL 파일에 `event: "audit_hit"` 레코드가 기록됩니다.
