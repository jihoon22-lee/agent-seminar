# V2-01: v1 → v2 설정 마이그레이션 비교

- **난이도**: ★☆☆ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

v1 형식(`v1-style/opencode.json`)과 v2 형식(`v2-style/opencode.jsonc`)을 `opencode --standalone debug config`로 읽었을 때 v2가 설정을 어떻게 정규화하는지 직접 확인합니다.

- v1의 `"permission": { "bash": { ... } }`는 v2에서 자동으로 `"permissions": [ { "action": "shell", "resource": ..., "effect": ... } ]` 배열로 변환됩니다 (`bash` → `shell`).
- v1의 `"mcp": { "<이름>": ... }`는 v2에서 `"mcp": { "servers": { "<이름>": ... } }`로 정규화됩니다.
- 반면 v1 플러그인 함수(`@opencode-ai/plugin`)는 v2에서 동작하지 않으며 `@opencode/plugin`의 `Plugin.define`으로 옮겨야 합니다(V2-07 참고).

## 따라 하기

```bash
cd examples/opencode-v2/01-migration-v1-to-v2
opencode --standalone debug config   # v1-style/, v2-style/ 안에서 각각 실행 비교
python3 check.py
```

## 기대 결과

두 폴더 모두 `debug config`의 `document` 항목 안에서 `permissions` 배열(`action: "shell"`)과 `mcp.servers.glossary`로 동일한 정규화 결과를 출력합니다.
