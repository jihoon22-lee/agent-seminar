---
description: Guard destructive SQL DDL in write calls on migrations for reviewer/scout agents
condition:
  - 'DROP\s+TABLE|TRUNCATE\s+TABLE'
scope:
  - tool:write
globs:
  - 'db/migrations/**/*.sql'
agents:
  - reviewer
  - scout
---
`reviewer` / `scout` 에이전트는 `db/migrations/**/*.sql`에 `DROP TABLE` 또는 `TRUNCATE TABLE`을 새로 작성(`write`)할 수 없습니다.
무중단 스키마 변경(expand-and-contract) 전략을 제안하세요.
