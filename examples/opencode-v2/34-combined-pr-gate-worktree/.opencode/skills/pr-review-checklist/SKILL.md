---
name: pr-review-checklist
description: PR 변경 사항의 보안·품질·Diff 위생을 점검하고 구조화된 리뷰 판정을 작성하는 체크리스트. "PR 리뷰", "코드 리뷰", "머지 게이트" 요청에 사용한다.
---
# PR 게이트 리뷰 체크리스트

1. **VCS 상태 점검**: `pr_diff_gate` 도구를 호출해 보호 브랜치 여부, 변경 파일 목록, 금지 마커(`TODO(NO-MERGE)`, `DEBUG_SECRET`, 하드코딩 시크릿) 유무를 확인한다.
2. **핵심 코드 검토**: 변경 대상 파일(`src/...`)을 `read`로 확인한다.
   - 금액/수량 계산에서 음수·0·NaN 경계값 처리 여부
   - 임시 디버그 출력이나 비밀 키 하드코딩 부재 여부
3. **판정 출력 형식**:
   - 위반 0건이면 `[PR-VERDICT: APPROVE]`
   - 위반 1건 이상이면 `[PR-VERDICT: CHANGES_REQUESTED]` 와 구체적 수정 사유 명시
