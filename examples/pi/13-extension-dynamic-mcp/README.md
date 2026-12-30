# PI-13: `pi.registerMcpServer()` 동적 MCP 등록과 Codemode `parentToolCallId` 추적

- **난이도**: ★★★ · **모델**: 불필요 · **기준**: pi 1.11.0

## 무엇을 보여 주나

1. 정적 `.pi/mcp.json` 대신 Extension 코드에서 **`pi.registerMcpServer("dyn_catalog", ...)`**로 환경·권한에 따라 조건부로 MCP 서버를 등록합니다.
2. 모델이 `codemode` 스크립트 안에서 `tools.mcp__dyn_catalog__search(...)`를 호출할 때, 안쪽 MCP 호출이 바깥 `codemode`의 호출 ID를 **`parentToolCallId`**로 달고 `tool_call` 파이프라인을 통과한다는 사실을 추적 로그로 증명합니다.

## 따라 하기

```bash
cd examples/pi/13-extension-dynamic-mcp
python3 check.py
```
