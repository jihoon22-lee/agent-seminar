---
description: Disallow bare except clauses in Python via Tree-sitter AST
astCondition:
  - |
    except:
      $$$BODY
scope:
  - 'tool:edit(*.py)'
  - 'tool:write(*.py)'
---
Python에서 예외 타입을 생략한 bare `except:`를 사용하지 마세요.
`KeyboardInterrupt`와 `SystemExit`까지 삼켜 디버깅과 정상 종료를 방해합니다. 구체적인 예외(`except ValueError as exc:`)를 명시하세요.
