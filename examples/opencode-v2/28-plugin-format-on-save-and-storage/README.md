# V2-28: `execute.after` 저장 직후 자동 검증과 `ctx.storage` 영속 이력

- **난이도**: ★★★ · **모델**: 불필요 · **기준**: `opencode v2.6.7` · **v1 대응**: P9(`p9-format-on-save`) + v2 `ctx.storage`

## 목적

에이전트가 `write` 또는 `edit` 도구로 파일을 저장한 직후 자동으로 문법·린트 검사를 수행해 **모델이 다음 턴에 즉시 문제를 수정**하도록 피드백을 전달하고, 동시에 OpenCode v2 내장 영속 KV 저장소인 **`ctx.storage`**(`get`/`set`/`scan`)로 파일별 누적 검사 통계를 프로세스 재시작 이후에도 유지하는 패턴을 보여 줍니다.

1. **`ctx.tool.hook("execute.after")`**: `.py`(AST 문법, 미사용 import, `breakpoint()`)와 `.json`(JSON 문법, 키 정렬)을 자동 검증합니다.
2. **모델 피드백 주입(`ev.result.content`)**: 검사 결과를 도구 결과 텍스트 뒤에 `[auto-check]` 블록으로 덧붙여 모델이 바로 고칠 수 있게 합니다.
3. **`ctx.storage` 프로세스 간 영속화**: `file:<상대경로>` 키로 총 검사 수·이슈 횟수·정상 횟수·최근 이력을 저장하고, `ctx.storage.scan({ prefix: "file:" })`로 전체 추적 파일을 조회합니다.

## v1 대비 변화와 핵심 개념

| 항목 | opencode v1 (P9) | opencode v2 (`v2.6.7`) |
|---|---|---|
| 도구 결과 수정 위치 | `tool.execute.after(input, output)` → `output.output += ...` | `ctx.tool.hook("execute.after", ev)` → `ev.result.content[].text += ...` |
| 파일 경로 인자 이름 | `input.args.filePath` | `ev.input.path` (`edit`는 `path`, `oldString`, `newString`) |
| 상태 영속 저장소 | 없음 (직접 JSON 파일 작성 필요) | 내장 **`ctx.storage`** (`get`, `set`, `remove`, `scan({ prefix, limit })`) |
| 오류 안전성 | `after` 훅 throw 시 파일은 저장됐는데 모델만 실패로 오인 | 동일하게 `try/catch`로 감싸 **절대 throw 금지** |

### `ctx.storage.scan` 호출 규약 (v2.6.7 실증)

- `ctx.storage.scan()`처럼 인자를 생략하면 `TypeError: undefined is not an object (evaluating 'D.prefix')` 오류가 발생합니다.
- **반드시 객체 인자 `{ prefix: "file:" }`**(선택적 `limit`)를 넘겨야 하며, 반환 형태는 `{ entries: [{ key, value }], next? }`입니다.

## 파일 구성

```text
28-plugin-format-on-save-and-storage/
├── README.md                                       # 이 문서
├── scripts/validate_file.py                        # .py / .json 표준 라이브러리 검사기 (exit 0=정상, 1=이슈)
├── sample/demo.py                                  # 따라 하기용 샘플 Python 파일
├── .opencode/plugins/check-on-save-storage.ts      # execute.after 자동 검사 + ctx.storage 영속 플러그인
└── check.py                                        # 2회 별도 실행(프로세스 간 영속성) 자동 검증
```

## 실행 방법

```bash
cd examples/opencode-v2/28-plugin-format-on-save-and-storage
python3 check.py
```

검사기만 단독으로 시험해 볼 수도 있습니다:

```bash
python3 scripts/validate_file.py sample/demo.py
```

## 기대 결과

`python3 check.py` 실행 결과 (1차·2차 별도 `opencode run` 프로세스에 걸친 9개 항목):

```text
[PASS] 1차 opencode run 정상 종료
[PASS] write app.py 직후 미사용 import와 breakpoint() 진단이 [auto-check]로 모델에게 전달됨
[PASS] edit app.py 수정 직후 '문제 없음'과 '누적 검사 2회' 피드백이 모델에게 전달됨
[PASS] 깨진 JSON(config.json) 작성 직후 JSON 문법 오류 피드백이 전달됨
[PASS] 비대상 확장자(notes.txt)는 자동 검사를 건너뛰어 [auto-check] 피드백이 붙지 않음
[PASS] 2차 opencode run(별도 프로세스) 정상 종료
[PASS] 2차 프로세스에서도 ctx.storage가 유지되어 config.json 수정 결과가 '누적 검사 2회 · 정상 1회'로 보고됨
[PASS] 2차 부팅 시 ctx.storage.scan({ prefix: 'file:' })가 1차에서 저장한 file:app.py와 file:config.json을 복원함
[PASS] 최종 storage 레코드에 config.json의 2회 이력(issues -> clean)과 scan 키 목록이 정확히 저장됨
== 9 checks, 0 failed, 0 warnings
```

모델이 실제로 받는 도구 결과 예시:

```text
Created file successfully: app.py

[auto-check] app.py: 문제 2건 발견 (누적 검사 1회 · 이슈 1회). 다음 단계에서 수정하세요:
- 4행: 디버그용 breakpoint() 호출이 남아 있습니다. 제거하세요.
- 1행: 미사용 import 'os' — 사용하지 않으면 제거하세요.
```

## 실전 함정과 주의사항

1. **`execute.after`에서 예외를 던지지 마세요**:
   `execute.after` 시점에는 이미 디스크에 파일이 써진 상태입니다. 여기서 예외가 밖으로 나가면 모델은 파일 쓰기가 실패했다고 오해해 같은 내용을 반복 작성할 수 있습니다. 검사기 부재·타임아웃·파싱 오류는 모두 로그만 남기고 조용히 넘기세요.
2. **`ctx.storage.scan({})` vs `ctx.storage.scan({ prefix: "file:" })`**:
   v2.6.7에서 `scan({})`(prefix 미지정)은 빈 `{ entries: [] }`를 반환하는 동작이 관찰되었습니다. 키를 조회하려면 반드시 `file:` 같은 명시적 접두사 네임스페이스로 저장하고 `scan({ prefix: "file:" })`로 조회하세요.
3. **`edit` 도구 인자 이름 주의**:
   v2.6.7 내장 `edit` 도구의 스키마는 `path`, `oldString`, `newString`(camelCase)입니다. 플러그인에서는 호환성을 위해 `ev.input?.path || ev.input?.filePath`로 읽는 편이 안전합니다.
4. **외부 린터(`ruff`, `eslint`) 연동 시**:
   `spawnSync("ruff", ["check", "--output-format=concise", absPath], { timeout: 5000 })`처럼 셸을 거치지 않는 인자 배열과 타임아웃을 함께 지정하면 명령 인젝션과 무한 대기를 동시에 예방할 수 있습니다.
