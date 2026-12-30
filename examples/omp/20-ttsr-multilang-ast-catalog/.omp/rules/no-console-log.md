---
description: Disallow console.log calls in TypeScript via Tree-sitter AST
astCondition:
  - 'console.log($$$ARGS)'
scope:
  - 'tool:edit(*.ts)'
  - 'tool:write(*.ts)'
  - 'tool:edit(*.tsx)'
  - 'tool:write(*.tsx)'
---
TypeScript 프로덕션 코드에 `console.log(...)`를 남기지 마세요.
구조화된 팀 로거(`logger.info({ ... }, "message")`)를 사용하고 민감 필드는 마스킹하세요.
