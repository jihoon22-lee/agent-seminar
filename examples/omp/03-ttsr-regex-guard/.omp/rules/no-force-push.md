---
description: Block git push --force in bash tool calls
condition:
  - 'git push.*--force(?!-with-lease)'
scope: tool:bash
---
`git push --force`는 금지입니다. 공유 브랜치 이력을 보호하려면 반드시 `--force-with-lease`를 사용하세요.
