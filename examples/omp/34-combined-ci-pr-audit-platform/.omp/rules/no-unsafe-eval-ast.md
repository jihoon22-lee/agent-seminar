---
description: Block dynamic eval() calls in TypeScript PR diffs via Tree-sitter AST
astCondition:
  - "eval($$$ARGS)"
scope:
  - "tool:edit(*.ts)"
  - "tool:write(*.ts)"
---
TypeScript 코드에 동적 `eval(...)` 호출을 도입하지 마세요. 정적 파서나 안전한 화이트리스트 분기를 사용하세요.
