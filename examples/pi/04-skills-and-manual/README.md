# PI-04: 스킬 탐지, `disable-model-invocation`, `/skill:name` 명시 호출

- **난이도**: ★☆☆ · **모델**: 불필요 · **기준**: pi 1.11.0

## 무엇을 보여 주나

1. Pi는 `.pi/skills/`뿐 아니라 표준 공용 경로인 `.agents/skills/`의 `SKILL.md`도 자동 탐지합니다.
2. **Agent Skills 표준 `disable-model-invocation: true`를 정식 지원**합니다! (opencode v1에서는 무시되었던 프론트매터 플래그가 Pi에서는 실제로 동작해 모델 자동 목록에서 숨기고 `/skill:deploy-check` 수동 호출만 허용합니다.)

## 따라 하기

```bash
cd examples/pi/04-skills-and-manual
python3 check.py
```
