# OMP-08: `ExtensionAPI` 가드(`-e`)와 감사 로그

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

TTSR이 **스트림·패턴 기반의 실시간 개입**이라면, `ExtensionAPI`는 **프로세스 수준의 결정적 차단(`{ block: true }`)과 외부 감사 로깅**을 담당합니다.

- Pi와 동일한 `export default function (pi) { pi.on("tool_call", ...); pi.on("tool_result", ...); }` 인터페이스를 공유합니다.
- **중요 함정**: OMP의 `ExtensionAPI` 메서드는 unbound 메서드이므로 `const { on } = pi`로 구조분해하면 런타임 오류가 납니다. 반드시 `pi.on(...)`으로 호출하세요.

## 따라 하기

```bash
cd examples/omp/08-extension-tool-guard
python3 check.py
```
