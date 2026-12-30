# V2-08: 감사 로그(`execute.after`), 셸 환경 주입(`shell.hook`), 내장 스토리지(`ctx.storage`)

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

OpenCode v2 플러그인 컨텍스트(`ctx`)가 제공하는 세 가지 실무 기능을 한 번에 보여 줍니다.

1. **`ctx.storage`**: 별도 DB나 파일 없이 플러그인 상태를 영속 저장(`get` / `set` / `remove` / `scan`).
2. **`ctx.shell.hook("create.before")`**: 에이전트가 띄우는 셸 프로세스에만 `SEMINAR_TRACE_ID` 같은 환경 변수를 안전하게 주입.
3. **`ctx.tool.hook("execute.after")`**: 모델의 도구 실행 결과를 `logs/audit.jsonl`에 구조화된 감사 로그로 기록.

## 따라 하기

```bash
cd examples/opencode-v2/08-plugin-audit-shell
python3 check.py
```
