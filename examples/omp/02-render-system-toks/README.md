# OMP-02: `omp render-system` & `omp toks`로 컨텍스트 예산 투명하게 계측하기

- **난이도**: ★☆☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

다른 하네스에서는 모델에게 실제로 어떤 시스템 프롬프트가 나가는지 보려면 프록시나 가짜 LLM을 띄워야 합니다.
OMP는 **`omp render-system`**과 **`omp toks`**(오프라인 내장 토크나이저)를 CLI에 기본 탑재해, 모델 호출 없이도 시스템 프롬프트 원문·도구 스키마·토큰 비용을 즉시 계측합니다.

## 따라 하기

```bash
cd examples/omp/02-render-system-toks
omp render-system -p | head -n 40
omp render-system --tool bash
omp toks AGENTS.md
python3 check.py
```
