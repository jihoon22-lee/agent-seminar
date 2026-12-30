---
name: db-migration-guide
description: 안전한 DB 스키마 마이그레이션 절차. "마이그레이션", "스키마 변경" 요청에 사용한다.
---
# 안전한 DB 마이그레이션 절차
1. expand-and-contract 2단계 패턴을 사용한다.
2. 다운타임이 필요한 `DROP`은 별도 릴리스로 분리한다.
