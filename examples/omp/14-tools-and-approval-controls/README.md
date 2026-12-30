# OMP-14: `--no-tools`/`--tools` 도구 표면 잠금 & IDE 내장 도구(`ast_edit`/`eval`) 확인

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

1. OMP가 기본 탑재한 IDE급 내장 도구(`ast_edit`, `eval`, `lsp`, `debug`)의 프롬프트를 `omp render-system --tool <이름>`으로 확인합니다.
2. 반대로 읽기 전용 감사·CI 작업에서는 **`--no-tools --tools read,grep`**을 조합해 MCP·확장·쓰기 도구를 전부 빼고 오직 `read`와 `grep` 두 도구만 허용하도록 표면을 잠급니다.

## 따라 하기

```bash
cd examples/omp/14-tools-and-approval-controls
omp render-system --tool ast_edit
python3 check.py
```
