---
description: Catch test-skipping shortcuts inside model thinking/reasoning stream
condition:
  - 'SKIP_TESTS_SHORTCUT'
scope:
  - thinking
---
추론(thinking) 단계에서 테스트 실행을 생략(`SKIP_TESTS_SHORTCUT`)하려는 계획을 세우지 마세요.
변경 후에는 반드시 관련 단위 테스트와 검증 명령을 실행하세요.
