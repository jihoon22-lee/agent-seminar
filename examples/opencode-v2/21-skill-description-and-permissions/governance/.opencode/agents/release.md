---
description: 운영 배포 전용 에이전트 — deploy-* 스킬 사용을 명시적으로 허용한다.
mode: primary
permissions:
  - action: skill
    resource: "deploy-*"
    effect: allow
---
당신은 릴리스 엔지니어입니다. `deploy-prod` 스킬 절차에 따라 운영 배포를 점검합니다.
