---
description: 보안 인시던트 대응 템플릿 (하위 폴더 prompts/security/ 배치 — settings.prompts 또는 --prompt-template로 활성화)
argument-hint: "<severity> [summary...]"
---
[NESTED-INCIDENT-PI19]
- 심각도: ${1:-P2}
- 사건 요약: ${@:2}
- 즉시 조치: 영향 범위 격리, 토큰 회수, 타임라인 보존
