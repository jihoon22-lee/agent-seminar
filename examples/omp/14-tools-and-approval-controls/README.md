# OMP-14: `--no-tools`/`--tools` 도구 표면 잠금 & IDE 내장 도구(`ast_edit`/`eval`) 확인

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

1. `omp render-system --tool <이름>`으로 활성 도구의 프롬프트를 확인합니다. `eval` 프롬프트를 열면 `ast_edit`, `lsp` 같은 IDE급 내장 도구 안내가 함께 들어 있습니다. 기본 활성 목록에 없는 `ast_edit`을 직접 지정하면 `no active tool named ast_edit` 오류로 끝납니다.
2. 반대로 읽기 전용 감사·CI 작업에서는 `--no-tools --tools read,grep`을 조합해 MCP·확장·쓰기 도구를 전부 빼고 오직 `read`와 `grep` 두 도구만 허용하도록 표면을 잠급니다.

## 따라 하기

```bash
cd examples/omp/14-tools-and-approval-controls
omp render-system --tool eval
python3 check.py
```
