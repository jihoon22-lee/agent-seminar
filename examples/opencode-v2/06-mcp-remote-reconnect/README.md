# V2-06: 원격 Streamable HTTP MCP 서버와 헤더 인증

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

1. `mcp.servers.<name>`에 `"type": "remote"`, `"url"`, `"headers": { "Authorization": "Bearer {env:TEAM_MCP_TOKEN}" }`, `"oauth": false`로 팀 공용 HTTP MCP 서버를 붙입니다.
2. 토큰이 맞으면 Code Mode(`tools.team.service_health({})`)로 원격 결과를 받아오고, 서버가 재기동되어 새 인스턴스(`boot-2`)로 바뀌어도 세션 재구성 없이 다음 호출이 새 인스턴스에 자동 연결됩니다.

## 따라 하기

```bash
cd examples/opencode-v2/06-mcp-remote-reconnect
python3 check.py
```
