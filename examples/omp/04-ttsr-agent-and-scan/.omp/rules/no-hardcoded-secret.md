---
description: Disallow TODO_SECRET placeholder in source files
condition:
  - 'HARDCODED_SECRET_KEY'
scope:
  - 'tool:edit(*.ts)'
  - 'tool:write(*.ts)'
---
소스 코드에 비밀 키를 하드코딩하지 마세요. `omp secrets` 또는 환경 변수를 사용하세요.
