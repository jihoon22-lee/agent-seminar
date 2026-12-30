# V2-31: OpenCode v1 → v2 플러그인 실전 포팅 가이드 (5대 책임 1:1 변환)

- **난이도**: ★★☆ · **모델**: 불필요(`FakeLLM` 자동 검증) · **기준**: `opencode v2.6.7`

## 목적

v1(`1.19.x`)에서 작성된 5-in-1 팀 보안 플러그인(`v1-legacy-reference.js`)을 OpenCode v2(`2.6.7`)의 `Plugin.define` API(`v2-ported.ts`)로 완전히 옮기며 **실제로 깨지는 지점**을 코드와 실행 결과로 검증합니다.

1. `.env` 파일 읽기/셸 우회 차단
2. 도구 출력 내 API 키·Bearer 토큰 마스킹
3. 복합 셸 명령(`echo && git push --force`) 동적 권한 거부(`deny`)
4. 셸 실행 시 추적 환경 변수(`TEAM_TRACE_ID`) 주입
5. 구조화된 JSONL 감사 로그 기록

그리고 v1 파일을 `.opencode/plugins/`에 그대로 두었을 때 `opencode v2.6.7`이 **어떤 경고와 함께 fail-open(보안 가드 미작동)** 으로 흘러가는지 직접 재현합니다.

## v1 대비 변화 (1:1 포팅 치트시트)

| 책임 | v1 (`1.19.5`, `v1-legacy-reference.js`) | v2 (`2.6.7`, `v2-ported.ts`) |
|---|---|---|
| 패키지/진입점 | `export const Name = async ({ directory }) => ({ ... })` | `import { Plugin } from "@opencode/plugin"` + `export default Plugin.define({ id, async setup(ctx) { ... } })` |
| 작업 디렉터리 | 인자 `{ directory }` | `ctx.location.directory` |
| 도구 실행 전 훅 | `"tool.execute.before": (input, output) => ...` | `await ctx.tool.hook("execute.before", (ev) => ...)` |
| 셸 도구명 / 파일 인자 | `input.tool === "bash"`, `output.args.filePath` | `ev.tool === "shell"`, `ev.input.path` (`filePath`는 호환용 보조 확인) |
| 도구 출력 변조 | `output.output = redact(output.output)` | `ev.result.content[].text` (배열 순회) + `ev.result.output` |
| 동적 권한 거부 | `"permission.ask"` / `"permission.asked"` | `await ctx.permission.hook("evaluate", (ev) => { ev.effect = "deny"; })` (`ev.resources` 배열 제공) |
| 셸 환경 변수 주입 | `"shell.env": (_in, out) => { out.env.X = ... }` | **`await ctx.shell.hook("create.before", (ev) => { ev.env = { ...ev.env, X: ... }; })`** |

> **v2.6.7 실측 중요 발견 (`shell.hook("env")` vs `shell.hook("create.before")`)**:
> `opencode v2.6.7`에서 `ctx.shell.hook("env", ...)`는 등록 시 예외를 던지지 않지만 **실제 셸 실행 시 발화하지 않습니다.** 셸 환경 변수 주입은 반드시 `ctx.shell.hook("create.before", (ev) => ...)`를 사용해야 합니다(`ev` 키: `command`, `cwd`, `timeout`, `shell`, `env`). 이 예제의 `v2-ported.ts`와 `check.py`가 두 훅을 동시에 등록해 실동작 차이를 증명합니다.

## 파일 구성

```
31-plugin-v1-to-v2-porting/
├── README.md
├── v1-legacy-reference.js              # v1 스타일 원본 참조 (check.py가 격리 프로젝트에 투입해 fail-open 증명)
├── .env.example                        # 허용되는 환경 변수 템플릿
├── sample-leak.log                     # 시크릿 마스킹 검증용 샘플 로그(sk-live-*, Bearer *)
├── .opencode/
│   └── plugins/
│       └── v2-ported.ts                # Plugin.define 기반 5대 책임 완전 포팅 본체
└── check.py                            # 5대 책임 실동작 + v1 레거시 투입 프로브(총 9 checks)
```

## 실행 방법

```bash
cd examples/opencode-v2/31-plugin-v1-to-v2-porting
python3 check.py
```

레거시 v1 플러그인의 로드 실패 로그를 CLI에서 직접 확인하려면 임시 폴더의 `.opencode/plugins/`에 `v1-legacy-reference.js`를 넣고 `--print-logs --log-level warn`을 붙여 실행합니다.

```bash
opencode --standalone --print-logs --log-level warn run --auto "안녕"
```

## 기대 결과

`python3 check.py` 실행 시 9개 항목이 모두 `[PASS]`로 통과합니다.

- **Part 1 (`v2-ported.ts`)**:
  - `.env`에 대한 `read(path)` 및 `shell(cat .env)` 모두 차단, `.env.example` 읽기 허용
  - `sample-leak.log`의 `sk-live-...`, `Bearer ...`가 `[REDACTED-API-KEY]`, `Bearer [REDACTED-TOKEN]`으로 치환되어 원문이 LLM 요청 본문에 전혀 나타나지 않음
  - `echo prep && git push --force origin main`이 `ev.resources` 2개 원소로 분해된 뒤 `permission.evaluate`에서 동적 `deny`로 차단됨
  - `shell` 실행 결과 `TRACE=v2-ported-trace RUNTIME=opencode-v2 ENV_HOOK=` 출력 (`create.before`만 발화)
  - `logs/v2-ported.jsonl`에 `loaded`, `blocked`, `permission.evaluate`, `shell.create.before`, `tool.after`(`redactedCount >= 2`) 모두 기록
- **Part 2 (`v1-legacy-reference.js` 그대로 투입)**:
  - `opencode run`은 종료 코드 `0`으로 그대로 실행되며, stderr에 `PluginModule.LoadError: Plugin must export a default definition with an id and an effect or setup function. (cause: SchemaError(Missing key at ["default"]))` 경고 출력
  - v1 가드가 로드되지 않아 `.env`의 비밀 값이 그대로 모델에게 노출됨 (**fail-open**)

## 실전 함정 및 주의사항

1. **v1 보안 플러그인을 v2에 그대로 두면 "조용히 fail-open" 됩니다.**
   에러로 세션이 중단되지 않고 플러그인만 건너뛰므로, 마이그레이션 시 반드시 `logs/*.jsonl` 같은 기동 마커와 CI 자동 검증(`check.py`)으로 로드 여부를 확인해야 합니다.
2. **`output.output`만 치환하면 모델에게 원본 시크릿이 그대로 전달됩니다.**
   v2 `execute.after`에서 모델 컨텍스트로 들어가는 실제 페이로드는 `ev.result.content[].text`입니다. `ev.result.output`과 `ev.result.content`를 모두 마스킹하세요.
3. **`filePath`만 검사하면 v2 내장 `read`/`write`/`edit`를 놓칩니다.**
   v2 내장 파일 도구의 인자 이름은 `path`입니다. 포팅 기간에는 `inp.path ?? inp.filePath`로 둘 다 확인하는 편이 안전합니다.
4. **`shell.hook("env")`는 예외 없이 무시됩니다 (`v2.6.7`).**
   v1의 `"shell.env"`를 기계적으로 `ctx.shell.hook("env", ...)`로 옮기면 에러도 안 나면서 환경 변수가 주입되지 않습니다. `ctx.shell.hook("create.before", ...)`를 사용하세요.
5. **보조 모듈/상수 export 자유도 개선**: v1에서는 플러그인 파일에서 비함수 값을 export하면 파일 전체가 실패했지만, v2는 `export default Plugin.define(...)`를 기준으로 검증하므로 내부 헬퍼 관리가 훨씬 깔끔합니다.
