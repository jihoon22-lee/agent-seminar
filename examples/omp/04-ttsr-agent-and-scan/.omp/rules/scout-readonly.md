---
description: Prevent scout subagent from running write/deploy commands
condition:
  - 'kubectl apply|terraform apply'
agents:
  - scout
scope: tool:bash
---
`scout` 탐색 전용 서브에이전트는 인프라 변경 명령(`kubectl apply`, `terraform apply`)을 실행할 수 없습니다.
