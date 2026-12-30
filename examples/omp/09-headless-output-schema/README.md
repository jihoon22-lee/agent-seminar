# OMP-09: `--output-schema`로 CI용 구조화 JSON 출력 강제하기

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

CI 파이프라인이나 자동화 스크립트에서 에이전트의 자유 서술형 텍스트를 정규식으로 파싱하면 쉽게 깨집니다.
OMP의 **`--output-schema <schema.json>`**은 헤드리스 실행에 전용 **`yield`** 도구를 주입해, 모델이 지정된 JSON Schema(또는 JTD)에 정확히 부합하는 데이터를 제출할 때만 성공(`yielded: true`)시키고, `--output-schema-mode strict`(기본)에서는 스키마 위반 시 exit code 4로 실패시킵니다.

## 따라 하기

```bash
cd examples/omp/09-headless-output-schema
python3 check.py
```
