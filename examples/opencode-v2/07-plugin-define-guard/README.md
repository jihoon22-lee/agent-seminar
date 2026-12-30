# V2-07: `Plugin.define`으로 v1 `.env` 가드 포팅하기

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

v1의 P1(`.env` 차단 플러그인)을 OpenCode v2의 새 API로 완전히 옮긴 예제입니다.

| 항목 | v1 (`1.19.5`) | v2 (`2.6.7`) |
|---|---|---|
| 패키지 | `@opencode-ai/plugin` (npm 설치 필요) | `@opencode/plugin` (런타임 내장, 설치 지연 0) |
| 진입점 | `export const EnvGuard = async ({ directory }) => ({ ... })` | `export default Plugin.define({ id, async setup(ctx) { ... } })` |
| 훅 등록 | 반환 객체 키 `"tool.execute.before"` | `await ctx.tool.hook("execute.before", (event) => ...)` |
| 셸 도구명 | `bash` | `shell` |
| 작업 경로 | `directory` 인자 | `ctx.location.directory` |

## 따라 하기

```bash
cd examples/opencode-v2/07-plugin-define-guard
python3 check.py
```
