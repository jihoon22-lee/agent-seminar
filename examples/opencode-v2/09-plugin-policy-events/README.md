# V2-09: 권한 평가 훅(`ctx.permission.hook`)과 이벤트 구독(`ctx.event.subscribe`)

- **난이도**: ★★★ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

v1에서는 `permission.ask` 훅이 호출되지 않는 한계가 있었지만, v2에서는 **`ctx.permission.hook("evaluate")`**가 모든 도구 권한 평가 시점에 정식으로 호출됩니다.

- 정적 `opencode.jsonc` 정책이 `allow`로 판정한 요청이라도, 플러그인이 런타임 조건(`curl ... | sh` 등)을 검사해 `event.effect = "deny"`로 동적 격상할 수 있습니다.
- `ctx.event.subscribe(...)`로 세션·메시지·권한 이벤트를 한곳에서 구독합니다.

## 따라 하기

```bash
cd examples/opencode-v2/09-plugin-policy-events
python3 check.py
```
