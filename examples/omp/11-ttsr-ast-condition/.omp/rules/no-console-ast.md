---
description: Disallow console.log calls in TypeScript via Tree-sitter AST pattern
astCondition:
  - 'console.log($$$ARGS)'
scope:
  - 'tool:edit(*.ts)'
  - 'tool:write(*.ts)'
---
TypeScript 소스 코드에 `console.log(...)`를 남기지 마세요. 구조화된 팀 로거(`logger.info(...)`)를 사용하세요.
