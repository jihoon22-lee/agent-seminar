---
name: deploy-check
description: 운영 배포 전 체크리스트. 사용자가 명시적으로 /skill:deploy-check로 호출할 때만 사용한다.
disable-model-invocation: true
---
# 운영 배포 수동 체크리스트

1. 카나리 롤아웃 비율을 5%로 시작한다.
2. 완료 시 `[DEPLOY-MANUAL-ONLY]`를 출력한다.
