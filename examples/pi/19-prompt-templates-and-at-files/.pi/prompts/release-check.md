---
description: 릴리스 사전 점검 템플릿 (위치 인자·기본값·슬라이스·전체 인자 데모)
argument-hint: "[service] [env] [focus...]"
---
[RELEASE-TEMPLATE-PI19]
- 대상 서비스: ${1:-core-api}
- 배포 환경: ${2:-staging}
- 앞 2개 보조 인자: ${@:2:2}
- 나머지 점검 항목: ${@:3}
- 전체 인자: ${@:-none}
