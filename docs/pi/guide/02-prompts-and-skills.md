# 2. 프롬프트 템플릿과 스킬

기준 버전: **pi 1.11.0** · 관련 예제: [PI-03](../../../examples/pi/03-prompt-templates/), [PI-04](../../../examples/pi/04-skills-and-manual/)

## Prompt Templates (`.pi/prompts/*.md`)

코드 한 줄 없이 Markdown 파일 이름으로 즉시 `/명령`을 만듭니다.

```markdown
---
description: 변경된 코드의 리뷰 포인트를 점검
argument-hint: "[focus] [extra...]"
---
스테이징된 변경 사항을 리뷰해 주세요.
- 핵심 관점: ${1:-정확성, 보안, 오류 처리}
- 추가 지시: ${@:2}
```

- 지원 치환: `$1`, `$2`, `$@` / `$ARGUMENTS`, `${1:-default}`, `${@:N}`, `${@:N:L}`
- 셸처럼 따옴표 인자(`/review "race condition" SQL`)를 하나의 `$1`로 파싱합니다.
- 편집 후 세션 안에서 `/reload`하면 바로 반영됩니다.

## Skills (`SKILL.md`)

Pi는 [Agent Skills 명세](https://agentskills.io/specification)를 충실히 구현합니다.

- 탐색 경로: `~/.pi/agent/skills/`, `.pi/skills/`, **`~/.agents/skills/`**, **`.agents/skills/`**
- **점진적 공개**: 평소에는 시스템 프롬프트에 `name`, `description`, 경로만 들어가고, 필요할 때 모델이 `read`로 `SKILL.md`를 읽거나 사용자가 `/skill:<이름>`으로 강제 로드합니다.
- **`disable-model-invocation: true` 정식 지원**: 운영 배포 같은 위험·수동 전용 절차에 이 플래그를 붙이면 모델 자동 선택 목록에서 완전히 숨겨지고, 사용자가 `/skill:deploy-check`로 직접 부를 때만 본문이 주입됩니다(PI-04에서 실증).

## 언제 무엇을 고를까?

- **Prompt Template**: 사용자가 항상 `/명령`으로 직접 실행하는 짧은 지시문 + 인자 치환
- **Skill**: 모델이 상황에 따라 스스로 선택하거나, 참고 문서·스크립트가 여러 파일로 딸려 있는 업무 매뉴얼
- **Extension**: 도구 차단·외부 상태·커스텀 도구·UI처럼 실행 코드가 필요할 때
