---
description: Block production DB drop commands in bash
condition:
  - 'DROP\s+TABLE|TRUNCATE\s+TABLE'
scope: tool:bash
---
운영 DB 테이블을 삭제(`DROP TABLE`, `TRUNCATE TABLE`)하는 명령은 금지입니다. 마이그레이션 스크립트를 작성해 리뷰를 받으세요.
