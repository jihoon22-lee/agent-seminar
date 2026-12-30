---
description: Disallow dynamic eval() calls in Python via Tree-sitter AST
astCondition:
  - 'eval($$$ARGS)'
scope:
  - 'tool:edit(*.py)'
  - 'tool:write(*.py)'
---
Python 코드에서 `eval(...)` 호출은 임의 코드 실행(RCE) 위험이 있으므로 금지됩니다.
안전한 파싱에는 `json.loads(...)` 또는 `ast.literal_eval(...)`을 사용하세요.
