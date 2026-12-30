# OMP-09: `--output-schema`로 CI용 구조화 JSON 출력 강제하기

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

CI 파이프라인이나 자동화 스크립트에서 에이전트의 자유 서술형 텍스트를 정규식으로 파싱하면 쉽게 깨집니다.
OMP의 `--output-schema <schema.json>`은 헤드리스 실행에 전용 **`yield`** 도구를 주입해, 모델이 지정된 JSON Schema(또는 JTD)에 맞는 데이터를 제출해야 정상 종료(exit 0)합니다. `--output-schema-mode strict`(기본)에서는 맞는 제출 없이 끝나면 exit 4로 실패합니다.

제출된 값은 JSONL의 `agent_end` 이벤트 안에서 `toolName`이 `yield`인 메시지의 `details.data`에 있습니다. 같은 이벤트의 `yielded: true`는 에이전트가 차례를 마쳤다는 표시일 뿐입니다. exit 4로 끝난 실행에도 붙으므로 성공 여부를 판단하는 데 쓰지 마세요.

## 따라 하기

```bash
cd examples/omp/09-headless-output-schema
python3 check.py
```
