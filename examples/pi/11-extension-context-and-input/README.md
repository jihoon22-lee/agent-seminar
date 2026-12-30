# PI-11: `before_agent_start` 동적 시스템 프롬프트 주입 & `input` 전처리 훅

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: pi 1.11.0

## 무엇을 보여 주나

1. **`pi.on("before_agent_start")`**: 매 턴마다 현재 환경(`SEMINAR_ENV`), 브랜치, 날짜 같은 동적 메타데이터를 `systemPrompt`에 주입합니다.
2. **`pi.on("input")`**: `?quick <주제>` 같은 사용자 단축 문법을 감지해 `{ action: "transform", text: ... }`로 프롬프트를 구조화 확장합니다.

## 따라 하기

```bash
cd examples/pi/11-extension-context-and-input
python3 check.py
```
