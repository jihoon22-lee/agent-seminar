# V2-04: 스킬 점진적 공개와 다중 경로(`.opencode/skills`, `.agents/skills`)

- **난이도**: ★☆☆ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

1. OpenCode v2는 `.opencode/skills/`뿐 아니라 하네스 표준 공용 경로인 `.agents/skills/`도 자동으로 탐지합니다.
2. 요청 초기에는 모델에게 스킬의 `name`과 `description`만 전달되고(점진적 공개), 모델이 `skill` 도구를 호출하는 순간 `SKILL.md` 본문이 대화 컨텍스트로 로드됩니다.
3. v2에서는 파일 감시(inotify)가 활성화되어 있어 스킬 파일을 수정·추가해도 세션을 재시작하지 않고 다음 턴에 바로 반영됩니다.

## 따라 하기

```bash
cd examples/opencode-v2/04-skills-hotreload
python3 check.py
```
