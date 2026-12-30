# OMP-12: `before_agent_start` 컨텍스트 주입 & `tool_result` 시크릿 마스킹

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

1. `pi.on("before_agent_start")`로 현재 클러스터/배포 환경(`[OMP-RUNTIME-CTX]`)을 매 턴 시스템 프롬프트에 동적으로 주입합니다.
2. `pi.on("tool_result")`로 `read`/`bash` 출력에 섞여 들어온 API 키와 Bearer JWT를 모델 전달 전 자동 마스킹합니다.

## 따라 하기

```bash
cd examples/omp/12-extension-context-and-redaction
python3 check.py
```
