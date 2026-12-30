---
description: Disallow panic() calls in Go production code via Tree-sitter AST
astCondition:
  - 'panic($$$ARGS)'
scope:
  - 'tool:edit(*.go)'
  - 'tool:write(*.go)'
---
Go 서비스 코드에서 `panic(...)`을 직접 호출하지 마세요.
호출자가 복구할 수 있도록 `fmt.Errorf("...: %w", err)` 형태의 명시적 `error` 반환을 사용하세요.
