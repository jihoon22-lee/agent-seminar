# 2. 스킬: 점진적 공개, 공용 경로, 서버 제공 스킬

기준 버전: **opencode v2.6.7** · 관련 예제: [V2-04](../../../examples/opencode-v2/04-skills-hotreload/)

## 파일시스템 스킬과 크로스 하네스 공용화

v1에서 작성한 `SKILL.md` 스킬은 **한 줄도 고치지 않고 v2에서 그대로 동작**합니다.

- 탐색 위치:
  - 프로젝트: `.opencode/skills/<id>/SKILL.md`, `.agents/skills/<id>/SKILL.md`, `.claude/skills/<id>/SKILL.md`
  - 전역: `~/.config/opencode/skills/`, `~/.agents/skills/`
- **추천 패턴**: `opencode v2`, `pi`, `omp`를 함께 쓰는 팀이라면 공용 절차 스킬을 **`.agents/skills/`**에 두어 세 하네스가 동일한 매뉴얼을 공유하게 만듭니다.

## 점진적 공개와 핫리로드

1. 초기 모델 요청에는 모든 스킬의 `name`과 `description`만 들어갑니다(`SKILL.md` 본문은 포함되지 않음).
2. 모델이 `skill` 도구를 호출하는 시점에만 본문이 대화 컨텍스트에 주입됩니다.
3. v2 서버는 `.opencode/` 디렉터리를 실시간 감시하므로 스킬을 편집하거나 새로 추가해도 세션을 재시작할 필요가 없습니다.

```markdown
---
name: release-checklist
description: 배포 전 릴리스 체크리스트와 변경 사항 요약을 점검한다. "릴리스 점검", "배포 체크리스트" 요청에 사용한다.
---
# 릴리스 체크리스트
1. CHANGELOG.md 최신 항목 확인
2. 테스트 결과와 롤백 절차 3줄 요약
```

## v2 신기능: MCP 서버 제공 스킬 (`<server>:<skill>`)

OpenCode v2에서는 원격/로컬 MCP 서버가 자체적인 업무 절차 스킬을 `<server>:<skill>` 네임스페이스로 노출할 수 있습니다.
외부 서버가 제공하는 지시문은 프롬프트 인젝션 위험이 있으므로, v2는 버전별 승인 플로우를 통해 사용자가 승인한 버전의 스킬만 에이전트에 로드합니다.

## 주의: `debug skill` 명령의 변화

v1에 있던 `opencode debug skill` 서브커맨드는 v2.6.7의 `opencode debug` 목록(`agents`, `config`, `heap-dump`, `paths`)에서 제거되었습니다. 스킬 로드 여부는 TUI, `FakeLLM`을 이용한 `check.py`([V2-04](../../../examples/opencode-v2/04-skills-hotreload/)), 또는 플러그인의 `ctx.skill.list()`로 확인합니다.
