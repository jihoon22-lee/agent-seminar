# V2-14: `ctx.tool.transform`(`reg.update`)으로 내장 도구 설명 보강 & 리소스 인트로스펙션

- **난이도**: ★★★ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

v1의 `tool.definition` 훅처럼 내장 도구의 설명을 바꾸고 싶을 때, v2에서는 `ctx.tool.transform`의 **`reg.update("read", ...)`**를 사용합니다.
동시에 `ctx.app.version`, `ctx.skill.list()`, `ctx.agent.list()`로 플러그인 내부에서 하네스 상태를 직접 조회하는 패턴을 보여 줍니다.

## 따라 하기

```bash
cd examples/opencode-v2/14-plugin-dynamic-transform
python3 check.py
```
