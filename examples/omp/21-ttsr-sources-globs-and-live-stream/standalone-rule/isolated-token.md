---
description: Standalone rule tested via -r without loading project .omp/rules/
condition:
  - 'ISOLATED_FORBIDDEN_TOKEN'
scope:
  - text
---
`-r` 단독 검증용 규칙입니다. 프로젝트 `.omp/rules/` 탐색을 건너뛰고 이 규칙만 평가합니다.
