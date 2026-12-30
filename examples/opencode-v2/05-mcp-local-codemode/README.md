# V2-05: 로컬 MCP 서버(`mcp.servers`)와 v2 Code Mode(`execute`)

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

OpenCode v2에서는 MCP 도구가 기본으로 **Code Mode(`execute` 도구)**를 통해 노출됩니다.
1. 모델에게 수십 개의 개별 MCP 도구 스키마를 매 턴마다 쏟아 넣는 대신, `execute` 안에서 `await tools.glossary.lookup_term({ term: "롤백" })`처럼 JS 코드로 조합·필터링해 호출합니다.
2. 기존 습관대로 모델이 직접 `glossary_lookup_term`을 호출하더라도, v2가 자동으로 `<tool-repair>`로 `execute` 내부 실행으로 우회시켜 주고 다음 호출 방법을 안내합니다!

## 따라 하기

```bash
cd examples/opencode-v2/05-mcp-local-codemode
python3 check.py
```
