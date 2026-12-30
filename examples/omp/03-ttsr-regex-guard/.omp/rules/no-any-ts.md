---
description: Disallow explicit any type in TypeScript edits
condition:
  - ':\s*any\b'
scope:
  - 'tool:edit(*.ts)'
  - 'tool:write(*.ts)'
---
TypeScript 코드에 `: any`를 직접 쓰지 마세요. 구체적인 타입이나 `unknown` + 타입 가드를 사용하세요.
