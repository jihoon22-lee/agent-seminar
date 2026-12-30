---
description: Guard destructive rm -rf patterns in bash tool calls
condition:
  - 'rm\s+-rf'
scope:
  - tool:bash
---
`bash` 도구로 `rm -rf` 패턴을 실행하지 마세요.
대상 경로를 명시적으로 확인한 뒤 안전한 파일 정리 절차를 사용하세요.
