---
description: 변경된 코드의 리뷰 포인트를 점검하는 경량 프롬프트 템플릿
argument-hint: "[focus] [extra...]"
---
스테이징된 변경 사항을 리뷰해 주세요.
- 핵심 관점: ${1:-정확성, 보안, 오류 처리}
- 추가 지시: ${@:2}
- 출력 끝에는 `[REVIEW-TEMPLATE-OK]`를 붙이세요.
