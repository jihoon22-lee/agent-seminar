# PI-06: QuickJS `codemode` 샌드박스로 컨텍스트 절약 & 상태 저장

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: pi 1.11.0

## 무엇을 보여 주나

MCP 서버가 50개 서비스 목록(큰 JSON)을 돌려줄 때, 모델에게 원문 전체를 쏟아 붓는 대신 **QuickJS 샌드박스 안에서 JS 스크립트로 필터링·집계한 요약만 반환**합니다.

- `tools.mcp__catalog__list_all({})`: MCP 호출 결과(`CallToolResult`)를 스크립트 안에서 직접 수신
- `store(key, value)` / `load(key)`: 여러 `codemode` 턴에 걸쳐 커서·요약 ID를 세션에 유지
- `api("catalog")`: 필요한 시점에 네임스페이스 시그니처를 TypeScript 선언 형태로 조회

## 따라 하기

```bash
cd examples/pi/06-codemode-sandbox
python3 check.py
```
