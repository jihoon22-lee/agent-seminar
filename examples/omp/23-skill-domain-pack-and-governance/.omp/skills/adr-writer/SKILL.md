---
name: adr-writer
description: 아키텍처 결정 기록(ADR)을 4자리 순번으로 신규 작성합니다. 기존 ADR은 불변으로 유지하고 templates/adr.md 양식을 따릅니다. "ADR 작성", "설계 결정 문서화" 요청에 사용합니다.
---
[SKILL-ADR-WRITER-OMP23]

# ADR 작성 절차

1. 먼저 동봉된 `templates/adr.md`를 `read`로 열어 필수 4섹션 양식을 확인합니다.
2. 기존 ADR 디렉터리(`docs/adr/`)의 가장 큰 번호를 확인해 다음 4자리 번호(`0002-...`)를 부여합니다.
3. 이미 승인된 기존 ADR 파일은 수정하거나 삭제하지 않습니다(불변 원칙). 새 결정으로 대체할 때는 상태에 `Supersedes ADR-XXXX`를 명시합니다.
4. 맥락, 결정, 대안 비교, 결과를 간결하고 검증 가능한 문장으로 작성합니다.
