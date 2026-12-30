# OMP-08: `ExtensionAPI` 가드(`-e`)와 감사 로그

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

TTSR이 **스트림·패턴 기반의 실시간 개입**이라면, `ExtensionAPI`는 **프로세스 수준의 결정적 차단(`{ block: true }`)과 외부 감사 로깅**을 담당합니다.

- Pi와 동일한 `export default function (pi) { pi.on("tool_call", ...); pi.on("tool_result", ...); }` 인터페이스를 공유합니다.
- `omp/19.8.11`의 `ExtensionAPI` 메서드는 `const { on } = pi`로 구조분해해도 바인딩이 유지됩니다. 이 저장소의 예제는 읽기 쉽도록 `pi.on(...)` 형태로 통일했습니다.

## 따라 하기

```bash
cd examples/omp/08-extension-tool-guard
python3 check.py
```
