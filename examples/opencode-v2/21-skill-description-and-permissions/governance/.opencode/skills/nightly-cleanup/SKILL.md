---
name: nightly-cleanup
description: 야간 임시 테이블 정리 절차. 자동 목록 노출을 끄기 위해 disable-model-invocation을 설정했다.
disable-model-invocation: true
---
# 야간 임시 테이블 정리 ([NIGHTLY-CLEANUP-BODY])

이 스킬은 `disable-model-invocation: true`가 설정되어 `<available_skills>` 목록에서는 숨겨지지만,
권한 규칙(`permissions` `deny`)이 없으므로 ID를 알고 직접 `skill({id: "nightly-cleanup"})`을 호출하면 로드된다.
