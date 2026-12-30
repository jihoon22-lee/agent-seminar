# OMP-13: `--system-prompt-template` 경량화 & `omp render-system` 토큰 예산 비교

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

OMP의 기본 시스템 프롬프트는 IDE 도구 안내가 풍부한 대신 길이가 큽니다.
CI나 단순 분류 작업처럼 프롬프트 비용을 극한으로 줄여야 할 때는 **`--system-prompt-template minimal-prompt.md`**로 기본 프롬프트를 교체하고, `omp render-system` + `omp toks`로 토큰 절감량을 수치로 바로 비교할 수 있습니다.

## 따라 하기

```bash
cd examples/omp/13-custom-system-prompt-template
omp render-system -p --system-prompt-template minimal-prompt.md
python3 check.py
```
