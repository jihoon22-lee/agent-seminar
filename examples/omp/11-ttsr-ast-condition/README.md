# OMP-11: Tree-sitter `astCondition` TTSR — 주석 오탐 없는 AST 스트림 룰

- **난이도**: ★★★ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

정규식(`condition`) 기반 룰은 주석(`// console.log(...)`)이나 문자열 설명에서도 오탐(false positive)을 일으킬 수 있습니다.
OMP의 **`astCondition`**은 Tree-sitter 구문 트리로 실제 코드 노드(`console.log($$$ARGS)`)만 정확히 포착해, 주석은 무시하고 실제 함수 호출에만 TTSR을 발동합니다.

> **주의**: `astCondition` 테스트는 파일 확장자로 언어를 추론하므로 `omp ttsr test` 시 반드시 `--source tool --path src/app.ts`를 함께 넘겨야 합니다.

## 따라 하기

```bash
cd examples/omp/11-ttsr-ast-condition
omp ttsr test --source tool --tool edit --path src/app.ts "console.log('hi', 123);"
omp ttsr test --source tool --tool edit --path src/app.ts "// console.log('comment')"
python3 check.py
```
