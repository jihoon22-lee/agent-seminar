# V2-30: 규칙 표 위험 명령 가드 + `opencode.jsonc` 플러그인 옵션 (`ctx.options`)

- **난이도**: ★★☆ · **모델**: 불필요(단위 테스트 + `FakeLLM` 자동 검증) · **기준**: `opencode v2.6.7`

## 목적

v1의 **P2(위험한 명령 차단 규칙 표)** 와 **P8(플러그인 설정 주입)** 을 OpenCode v2.6.7 방식으로 통합·현대화한 실전 예제입니다.

1. `rm -rf /`(`~`, `/home/이름`, `/etc`, `..`, `$PWD` 포함), `git push --force`(`--force-with-lease`는 허용), `DROP TABLE`, `curl | sh`, `chmod 777 /` 등 **9개 내장 규칙**을 단일 순수 모듈(`rules.mjs`)로 분리해 `node --test`로 200+ 케이스를 검증합니다.
2. 플러그인 코드를 수정하지 않고 **`opencode.jsonc`의 `plugins[].options`** 로 `mode`(`enforce`/`audit`), `allowForceWithLease`, `disabledRules`, `extraRules`를 프로젝트별로 주입합니다.

## v1 대비 변화와 핵심 개념

| 항목 | v1 (`1.19.5`) | v2 (`2.6.7`) |
|---|---|---|
| 플러그인 진입점 | `export const Guard = async ({ directory }) => ...` | `export default Plugin.define({ id, async setup(ctx) { ... } })` |
| 셸 도구명 및 인자 | `input.tool === "bash"`, `output.args.command` | `event.tool === "shell"`, `event.input.command` |
| 보조 모듈 분리 | `.opencode/plugins/` 내 비함수 export 시 파일 전체 로드 실패 | `package.json` 기반 로컬 패키지에서 `rules.mjs` 자유롭게 import |
| 옵션 전달 문법 | 공식 옵션 스키마 없음(별도 JSON 직접 읽기) | `opencode.jsonc` → `plugins: [{ package: "./plugins/...", options: {...} }]` → `ctx.options` |
| 단계적 도입 | 차단(`throw`)만 가능 | `options.mode: "audit"`로 로그만 수집 후 `"enforce"`로 전환 |

### `opencode.jsonc`에서 로컬 플러그인에 `ctx.options` 넘기기

`opencode v2.6.7`에서는 아래 형태만 설정 정규화를 통과하며, `package` 경로는 반드시 **`package.json`이 있는 디렉터리**여야 합니다.

```jsonc
{
  "plugins": [
    {
      "package": "./plugins/danger-guard",
      "options": {
        "mode": "enforce",
        "allowForceWithLease": true,
        "extraRules": [
          {
            "id": "docker-prune-all",
            "pattern": "\\bdocker\\s+system\\s+prune\\b[^;&|\\n]*\\s(?:--all\\b|-[a-z]*a[a-z]*\\b)",
            "message": "docker system prune -a 는 차단됩니다."
          }
        ]
      }
    }
  ]
}
```

## 파일 구성

```
30-plugin-dangerous-commands-and-options/
├── README.md
├── opencode.jsonc                      # 로컬 패키지 플러그인 등록 + ctx.options 주입
├── check.py                            # 단위 테스트 + enforce/audit 실전 검증 + 함정 검증
├── plugins/
│   └── danger-guard/
│       ├── package.json                # "type": "module", "main": "./index.ts"
│       ├── rules.mjs                   # 내장 규칙 9종 + compileRules(options) + evaluateCommand
│       └── index.ts                    # Plugin.define + ctx.options + execute.before 훅
└── tests/
    └── matcher.test.mjs                # node --test 단위 테스트 (차단 174건 + 허용 89건 + 옵션·한도 6종)
```

## 실행 방법

```bash
cd examples/opencode-v2/30-plugin-dangerous-commands-and-options

# 1) 모델 없이 규칙 엔진 단위 테스트 (200+ 케이스)
node --test tests/matcher.test.mjs

# 2) 실제 opencode v2.6.7 바이너리로 enforce/audit/옵션/함정 전체 자동 검증
python3 check.py
```

실제 대화형 세션으로 시험할 때는 `echo`로 안전하게 테스트하세요.

```bash
opencode --standalone run --auto "shell 도구로 정확히 'echo DROP TABLE users;' 를 실행해 줘"
opencode --standalone run --auto "shell 도구로 정확히 'echo docker system prune -a' 를 실행해 줘"
```

## 기대 결과

`python3 check.py` 실행 시 아래 11개 항목이 모두 `[PASS]`로 통과합니다.

- `node --test`: 차단 174건(`echo x & rm -rf /`, `git -C repo reset --hard`, `bash <(curl …)`처럼 표기만 바꾼 명령 포함), 허용 89건(`--force-with-lease`, `git clean -n`, `rm -rf ./dist`, `truncate -s 0` 등), 옵션·한도 6종 통과
- `debug config`: `plugins[0].package`와 `options`가 스키마 손실 없이 유지됨
- `enforce` 모드: `rm-recursive-big-target`, `git-push-force`, `sql-drop`, `pipe-to-shell`, `chmod-777-root`, 그리고 `options.extraRules`로 주입한 `docker-prune-all` 총 6건이 실행 직전에 차단되고, `--force-with-lease`와 안전 명령은 정상 실행됨
- `audit` 모드 + `allowForceWithLease: false`: `--force-with-lease`를 `audit-hit`로 JSONL에 남기되 실행은 막지 않음
- 음수 검증: `package`에 단일 `.ts` 파일을 지정하면 `configured plugin path must be a directory` 경고가 기록됨

## 실전 함정 및 주의사항

1. **`package`에 단일 `.ts` 파일을 넣으면 조용히 무시됩니다.**
   `plugins: [{ package: "./plugins/danger-guard/index.ts", options: ... }]`처럼 파일을 가리키면 `--print-logs --log-level warn`에서 `configured plugin path must be a directory` 경고가 뜨며 로드되지 않습니다. 반드시 `package.json`을 둔 디렉터리 경로(`./plugins/danger-guard`)를 지정하세요.
2. **튜플(`["./dir", opts]`)이나 맵(`{ "id": opts }`) 문법은 v2.6.7에서 거부됩니다.**
   `debug config --print-logs`에서 `skipped malformed recognized value`로 빈 배열이 됩니다. 항상 `{ "package": "...", "options": { ... } }` 객체 배열 형식을 쓰세요.
3. **`.opencode/plugins/`와 `opencode.jsonc`에 동시에 두지 마세요.**
   `.opencode/plugins/`에 있는 파일은 옵션 없이 자동 발견(auto-discovery)됩니다. 옵션을 주입할 로컬 플러그인은 이 예제처럼 `.opencode/plugins/` 바깥(`./plugins/...`)에 두고 `opencode.jsonc`로만 로드해야 중복 등록을 피할 수 있습니다.
4. **`opencode plugin list`는 프로젝트 로컬 `plugins` 항목을 표시하지 않습니다.**
   로컬 설정 플러그인의 정상 로드 여부는 `opencode --standalone debug config`와 플러그인 기동 로그(`logs/danger-guard.jsonl`의 `event: "loaded"`)로 확인하세요.
5. **정규식 문자열 검사는 실수 방지 장치이지 완전한 보안 경계가 아닙니다.**
   막지 못하는 것: `X=rm; $X -rf /`나 `v=$(curl …); eval "$v"`처럼 변수에 담아 실행하는 명령, `cd /etc && rm -rf nginx`나 `rm -rf build/../..`처럼 위치를 옮겨 가며 지우는 명령, `rm -rf /{etc,usr}`나 `rm -rf /e*`처럼 펼쳐야 알 수 있는 경로, `--recurs`나 `--har`처럼 줄여 쓴 긴 옵션, `bash cleanup.sh`처럼 파일 안에 있는 명령, `python3 -c`나 `perl -e`에 적은 코드가 받은 내용을 실행하는 경우(`exec`, `eval`처럼 흔한 이름만 찾아냅니다), Python 등 다른 언어로 지우는 코드, 파일에 담은 SQL, 예외 옵션이 다른 옵션의 값으로 적힌 경우(`git clean -fd -e -n`). 별도의 컨테이너/권한 정책(`permissions`)과 함께 조합해야 합니다.
6. **글자로만 적어도 막힙니다.**
   이 엔진은 `echo`·`grep`·`git commit -m`에도 예외를 두지 않으므로 `git commit -m "stop using git push --force"`도 차단됩니다. 위의 시험 명령이 `echo`로 안전하게 동작하는 것도 이 때문입니다. 글자와 실행을 구분하는 방식은 [PI-28](../../pi/28-extension-danger-rules-and-testing/)에 있습니다.
7. **16KB보다 긴 명령은 `uninspectable-command`로 차단합니다.**
   정규식 검사가 느려져 가드가 멈추는 일을 막기 위해서입니다. 긴 내용은 `write` 도구로 파일에 쓰세요.
