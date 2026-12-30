---
description: Disallow explicit any annotations and type assertions in TypeScript via Tree-sitter AST
astCondition:
  - 'const $X: any = $Y'
  - 'let $X: any = $Y'
  - 'var $X: any = $Y'
  - 'const $X: any[] = $Y'
  - 'let $X: any[] = $Y'
  - '$X as any'
  - 'type $T = any'
  - 'function $F($P: any) { $$$BODY }'
  - 'function $F($P: any): $R { $$$BODY }'
  - 'function $F($$$ARGS): any { $$$BODY }'
  - '($P: any) => $BODY'
  - '($$$ARGS): any => $BODY'
scope:
  - 'tool:edit(*.ts)'
  - 'tool:write(*.ts)'
  - 'tool:edit(*.tsx)'
  - 'tool:write(*.tsx)'
---
TypeScript 코드에 `any` 타입 애너테이션이나 `as any` 단언을 사용하지 마세요.
경계 입력에는 `unknown` + 런타임 스키마 검증(또는 타입 가드)을 사용하고, 내부 로직에는 구체적 타입이나 제네릭을 선언하세요.
