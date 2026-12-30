# 3. MCP와 QuickJS Codemode 샌드박스

기준 버전: **pi 1.11.0** · 관련 예제: [PI-05](../../../examples/pi/05-mcp-exposure-modes/), [PI-06](../../../examples/pi/06-codemode-sandbox/)

## `mcp.json`과 CLI 관리

```bash
pi mcp add filesystem -- npx -y @modelcontextprotocol/server-filesystem .
pi mcp add -l docs --url https://example.com/mcp --bearer-token-env-var DOCS_TOKEN
pi mcp list --json
pi mcp login <server>      # OAuth (CIMD / DCR / 등록 클라이언트 지원)
```

- 설정 위치: `~/.pi/agent/mcp.json`(전역), `.pi/mcp.json`(신뢰된 프로젝트)
- 도구 이름: `mcp__<server>__<tool>`
- `env`/`headers`에 `${VAR}`뿐 아니라 `!command` 명령 실행 결과 주입도 지원합니다. (레거시 SSE는 거부, Streamable HTTP만 지원)

## 4가지 Tool Exposure 전략

```json
{
  "mcpServers": {
    "catalog": {
      "command": "python3",
      "args": ["catalog_mcp.py"],
      "exposure": "deferred",
      "toolExposure": {
        "search": "direct",
        "get_*": "codemode",
        "delete_*": "hidden"
      }
    }
  }
}
```

- **`codemode` (기본값)**: 모델에 개별 스키마를 선언하지 않고 QuickJS `codemode` 도구로만 호출
- **`deferred`**: 평소 숨김, 모델이 `tool_search`로 찾은 도구만 다음 턴에 로드
- **`direct`**: 내장 도구처럼 매 턴 직접 선언
- **`hidden`**: 서버는 연결되지만 특정 위험 도구(`delete_*`)를 완전히 봉인

## QuickJS `codemode` 샌드박스의 위력

`codemode` 도구의 입력 파라미터는 **`code`**(raw JS async 함수 본문)입니다. Node API·파일시스템·네트워크가 없는 순수 QuickJS 샌드박스에서 오직 `tools.*`, `api()`, `store()`/`load()`, `models.classify()`만 접근할 수 있습니다.

- **컨텍스트 절약**: PI-06 예제처럼 MCP가 50개 항목 JSON을 반환해도, 스크립트 안에서 `.filter(...)`로 critical 5개만 추려 `return`하면 나머지 45개 노이즈는 모델 컨텍스트에 아예 들어가지 않습니다.
- **세션 트리 연동 상태 저장**: `store(key, value)` / `load(key)`는 성공한 턴의 세션 트리에 커스텀 엔트리로 저장되어 브랜치별 상태를 격리 유지합니다.
- **보안 파이프라인 통과**: `codemode` 안에서 부른 모든 도구 호출도 `Extension`의 `tool_call` / `tool_result` 훅을 그대로 거칩니다(`parentToolCallId` 포함).
