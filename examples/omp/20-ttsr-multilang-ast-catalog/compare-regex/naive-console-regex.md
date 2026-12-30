---
description: Naive regex rule for console.log (used only for regex-vs-AST false-positive contrast via -r)
condition:
  - 'console\.log\s*\('
scope:
  - 'tool:edit(*.ts)'
  - 'tool:write(*.ts)'
---
정규식 기반 `console.log` 감지(주석과 문자열 리터럴에서도 오탐이 발생하는 비교용 대조군).
