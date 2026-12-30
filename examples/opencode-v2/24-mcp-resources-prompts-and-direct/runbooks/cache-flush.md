# 캐시 플러시 런북 ([RUNBOOK:CACHE-FLUSH-SCAN])

1. 전체 `FLUSHALL` 대신 `SCAN` 기반 프리픽스 삭제(`session:*`, `price:*`)를 우선 적용한다.
2. 캐시 미스 급증에 대비해 DB 커넥션 풀 여유율(> 40%)을 먼저 확인한다.
