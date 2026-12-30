# 결제 API v2 변경 명세

[SPEC-ATTACHMENT-PI19]
- 엔드포인트: `POST /v2/payments/authorize`
- 변경 사항: `idempotency_key` 헤더 필수화 및 타임아웃 3000ms → 1500ms 단축
