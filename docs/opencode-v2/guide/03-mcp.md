# 3. MCP v2: `mcp.servers`, Code Mode(`execute`), 원격 재연결

기준 버전: **opencode v2.6.7** · 관련 예제: [V2-05](../../../examples/opencode-v2/05-mcp-local-codemode/), [V2-06](../../../examples/opencode-v2/06-mcp-remote-reconnect/)

## 설정 형식: `mcp.servers`

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "glossary": {
        "type": "local",
        "command": ["python3", "server.py"]
      },
      "team": {
        "type": "remote",
        "url": "http://127.0.0.1:3927/mcp",
        "oauth": false,
        "headers": { "Authorization": "Bearer {env:TEAM_MCP_TOKEN}" }
      }
    }
  }
}
```

CLI로도 바로 추가·관리할 수 있습니다:
```bash
opencode mcp add context7 --url https://mcp.context7.com/mcp
opencode mcp list
opencode mcp auth <server>
opencode mcp logout <server>
```

## v2의 핵심 혁신: MCP Code Mode (`execute` 도구)

v1에서는 MCP 서버를 5개만 붙여도 수십~수백 개의 도구 스키마가 매 모델 요청의 컨텍스트를 가득 채웠습니다.
**v2.6.7에서는 MCP 도구가 기본으로 Code Mode(`execute` 도구)로 묶여 제공**됩니다.

- 모델의 도구 목록에는 개별 `glossary_lookup_term` 대신 **`execute`** 하나만 보입니다.
- 모델은 `execute`에 짧은 JS 코드를 넘겨 여러 MCP 도구를 병렬 호출·필터링하고 필요한 요약만 반환받습니다:
  ```js
  const res = await tools.glossary.lookup_term({ term: "롤백" });
  return res;
  ```
- **자동 `<tool-repair>`**: 기존 모델이나 프롬프트가 `glossary_lookup_term`을 직접 호출하더라도 실패로 끝내지 않고, v2가 내부적으로 `execute`에서 `tools.glossary.lookup_term(input)`을 실행한 뒤 결과와 함께 다음 호출 방식을 알려 줍니다. (V2-05에서 실제 검증됨)

## 커넥션 풀링과 탄력적 재연결

- **공유 서비스 + 커넥션 풀링**: 백그라운드 서비스가 MCP 연결을 관리하므로 여러 프로젝트에서 같은 MCP 서버를 열 때마다 프로세스를 중복 기동하는 비용이 크게 줄어듭니다.
- **탄력적 재연결(Resilient Reconnect)**: 원격 HTTP MCP 서버가 배포·재시작되어 연결이 끊겨도 세션이 깨지지 않으며, 다음 도구 호출 시 자동으로 새 인스턴스에 다시 연결됩니다. (V2-06에서 `boot-1` → `boot-2` 전환 및 잘못된 토큰 401 차단 검증)
- **Streamable HTTP 서버 주의**: v2 클라이언트는 POST JSON-RPC 외에 GET/DELETE 프로브를 보낼 수 있으므로 직접 HTTP MCP 서버를 짤 때는 `GET → 405`, `DELETE → 204`를 깔끔하게 응답하도록 구현하세요.
