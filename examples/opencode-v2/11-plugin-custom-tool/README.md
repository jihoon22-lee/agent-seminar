# V2-11: `ctx.tool.transform`으로 커스텀 도구 등록하기

- **난이도**: ★★★ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

v1에서는 플러그인의 `tool` 훅 + 외부 `@opencode-ai/plugin` `tool()` 헬퍼(npm 설치 필요)로 커스텀 도구를 등록했습니다.
OpenCode v2에서는 내장 `@opencode/plugin`의 **`ctx.tool.transform((reg) => reg.add(...))`**로 별도 패키지 설치 없이 커스텀 도구를 등록하고, `options: { codemode: false }`로 직접 노출 여부까지 제어합니다.

- `reg` 메서드: `list`, `get`, `namespace`, `add`, `update`, `remove`
- **주의**: `execute()` 반환 객체에 `output` 필드를 넣으려면 도구 정의에 `output` JSON Schema를 함께 선언해야 합니다(선언 없이 `output`을 반환하면 런타임 검증 오류).

## 따라 하기

```bash
cd examples/opencode-v2/11-plugin-custom-tool
python3 check.py
```
