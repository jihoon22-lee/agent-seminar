# PI-28: 9대 위험 명령 규칙 엔진 (`node --test` 60+ 케이스) & `--guard-mode enforce|audit` CLI 플래그

- **난이도**: ★★☆ · **모델**: 불필요 (`node --test` + `FakeLLM` 자동 검증) · **기준**: `pi 1.11.0`

## 목적

보안 가드 확장을 **테스트 가능한 순수 모듈(`rules.mjs`)** 과 **Pi 런타임 어댑터(`index.ts`)** 로 분리해 설계하고, `pi.registerFlag("guard-mode", ...)`로 배포 단계에 맞춰 **감사 전용(`audit`) → 차단 강제(`enforce`)** 전환이 가능하도록 만든 실전 예제입니다.

1. **9개 위험 명령 카테고리 (`rules.mjs`)**:
   - `rm-recursive-root`: `rm -rf /`, `/*`, `~`, `$HOME`, `*`, `.`
   - `git-push-force`: `git push --force` / `-f` / `+branch` (`--force-with-lease`는 기본 허용)
   - `git-reset-hard`: `git reset --hard`
   - `pipe-to-shell`: `curl | sh`, `wget | sudo bash` 등
   - `chmod-recursive-777`: `chmod -R 777`, `chmod -R a+rwx`, `chmod 777 /...`
   - `sql-drop`: `DROP DATABASE / TABLE / SCHEMA`
   - `disk-wipe-mkfs-dd`: `mkfs.*`, `dd ... of=/dev/sd*|nvme*`
   - `docker-system-prune-all`: `docker system prune -a` / `--all` / `-af`
   - `fork-bomb-or-env-exfil`: `:(){ :|:& };:` 포크 폭탄, `env | curl`, `printenv | nc`, `curl -F file=@.env` 등 환경 변수 유출
2. **따옴표·명령 치환 인식 오탐 방지**:
   - `echo "rm -rf /"`, `printf "%s\n" "DROP TABLE users;"`, `grep "git reset --hard" README.md`, `git push --force-with-lease`, `rm -rf ./dist`, `dd if=/dev/zero of=./test.img` 같은 안전한 명령은 허용합니다.
   - 반면 `echo "$(rm -rf /)"` (명령 치환)이나 `echo "rm -rf /" | sh` (셸 파이프) 같은 우회는 놓치지 않고 차단합니다.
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
    └── rules.test.mjs                             # node --test 단위 테스트 (차단 39 + 허용 26 + 옵션 3)
```

## 실행 방법

```bash
cd examples/pi/28-extension-danger-rules-and-testing

# 1) 모델 없이 규칙 엔진 65+ 케이스 초고속 단위 테스트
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
