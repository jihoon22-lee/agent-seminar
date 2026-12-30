# PI-07: Extension `tool_call` 가드와 `tool_result` 감사 로그

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: pi 1.11.0

## 무엇을 보여 주나

`.pi/extensions/env-guard.ts` TypeScript 확장 하나로 다음 두 가지를 구현합니다.

1. **`pi.on("tool_call")`**: `{ block: true, reason }`을 반환해 `.env` 읽기와 위험 `bash` 명령을 실행 전에 차단합니다(`isToolCallEventType` 타입 가드 활용).
2. **`pi.on("tool_result")`**: 완료된 모든 도구 호출과 오류 여부를 `logs/pi-audit.jsonl`에 기록합니다.

> Pi에서는 MCP 호출과 `codemode` 내부 호출도 모두 동일한 `tool_call` / `tool_result` 파이프라인을 통과합니다.

## 따라 하기

```bash
cd examples/pi/07-extension-tool-guard
python3 check.py
```
