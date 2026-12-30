# 3. 스킬, Skillshare 레지스트리, MCP

기준 버전: **omp/19.8.11** · 관련 예제: [OMP-05](../../../examples/omp/05-skills-and-filtering/), [OMP-07](../../../examples/omp/07-mcp-and-only-mcp/)

## 스킬(`skill://`)과 글롭 필터링

- 탐색 경로: `~/.omp/agent/skills/`, `.omp/skills/`, 크로스 하네스 공용 **`.agents/skills/`**
- 시스템 프롬프트에는 `skill://<name>` 내부 URL과 1줄 설명으로 올라갑니다(`omp render-system -p`로 확인).
- **실행 시 필터링**: `--skills "release-*,docker"`로 작업에 필요한 스킬만 남기거나 `--no-skills`로 끄고 `--skill ./one-off`로 단일 스킬만 로드할 수 있습니다.
- **Skillshare 레지스트리(`skills.omp.sh`)**:
  ```bash
  omp skill search "pdf" --sort downloads
  omp skill install @alice/pdf-tools@^1.2
  omp skill version minor && omp skill publish --dry-run
  ```

## MCP (`.omp/mcp.json`)와 `--only-mcp`

```json
{
  "mcpServers": {
    "alpha": { "type": "stdio", "command": "python3", "args": ["mini_mcp.py", "alpha"] },
    "beta":  { "type": "stdio", "command": "python3", "args": ["mini_mcp.py", "beta"] }
  }
}
```

- OMP는 프로젝트의 `.omp/mcp.json` 서버 도구를 `mcp__<server>_<tool>` 형태로 등록하며, `omp render-system --tool-prompts`로 로드 여부를 즉시 확인할 수 있습니다.
- **선택 로딩(`--only-mcp`)**: 여러 서버가 등록되어 있어도 `omp --only-mcp alpha ...`로 필요한 서버만 띄워 시작 시간과 컨텍스트를 절약합니다(OMP-07에서 검증).
