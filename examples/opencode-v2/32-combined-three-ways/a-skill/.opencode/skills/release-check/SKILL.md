---
name: release-check
description: 릴리스 버전의 티켓 상태(완료 여부·QA 서명)를 검증하고 배포 노트를 생성하는 절차. "릴리스 검증", "배포 노트", "출시 가능 여부" 요청에 사용한다.
---
# 릴리스 티켓 검증 및 배포 노트 생성 (Skill 방식)

1. 아래 검증 스크립트를 `shell` 도구로 실행해 릴리스 판정(`READY` / `BLOCKED`)과 배포 노트를 결정적으로 생성한다.
   ```bash
   python3 .opencode/skills/release-check/scripts/release_validate.py --release <버전>
   ```
2. 출력된 JSON 의 `verdict`, `blockers`, `notes` 를 근거로 사용자에게 보고한다.
   - `verdict` 가 `BLOCKED` 이면 모든 블로커 티켓 ID 와 미충족 사유(`status`, `qa_signed`)를 반드시 나열한다.
   - 추측으로 티켓 상태를 판단하지 말고 스크립트 출력 그대로 인용한다.
