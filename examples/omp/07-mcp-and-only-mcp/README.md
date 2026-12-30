# OMP-07: `.omp/mcp.json`과 `--only-mcp` 선택 로딩

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

1. 프로젝트의 `.omp/mcp.json`에 등록된 stdio/HTTP MCP 서버는 OMP에서 `mcp__<server>_<tool>` 형태로 등록되고, `omp render-system --tool-prompts`로 로드 여부를 모델 없이 바로 확인할 수 있습니다.
2. 여러 MCP 서버(`alpha`, `beta`)가 설정돼 있어도 실행 시 **`--only-mcp alpha`**를 주면 해당 작업에 필요한 서버만 골라 연결해 기동 시간과 컨텍스트 비용을 줄입니다.

## 따라 하기

```bash
cd examples/omp/07-mcp-and-only-mcp
omp render-system --tool-prompts | grep mcp__
python3 check.py
```
