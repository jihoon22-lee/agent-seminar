# PI-02: `models.json` 커스텀 프로바이더와 `--mode json` 스트림

- **난이도**: ★☆☆ · **모델**: 불필요 · **기준**: pi 1.11.0

## 무엇을 보여 주나

1. `~/.pi/agent/models.json`에 사내 LLM 게이트웨이나 로컬 모델(OpenAI 호환 `openai-completions`, `openai-responses`, `anthropic-messages`)을 선언하는 구조.
2. `pi -p --mode json`이 출력하는 JSONL 이벤트 스트림(`session`, `agent_start`, `turn_start`, `message_start`, `message_end`, `agent_end`)을 파싱해 CI/스크립트에서 활용하는 방법.

## 따라 하기

```bash
cd examples/pi/02-models-and-provider
python3 check.py
```
