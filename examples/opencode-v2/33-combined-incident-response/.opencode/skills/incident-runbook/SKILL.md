---
name: incident-runbook
description: 운영 장애 경보·배포 이력·서비스 상태를 교차 분석해 포스트모템 보고서를 작성하는 런북. "장애 분석", "포스트모템", "인시던트 대응" 요청에 사용한다.
---
# 운영 장애 대응 런북 (v2)

1. **데이터 일괄 조회 (`execute` Code Mode)**:
   단일 `execute` 호출 안에서 두 MCP 서버를 함께 호출해 타임라인을 조합한다.
   - `tools.alerts.list_alerts({ service })`
   - `tools.alerts.recent_deploys({ service })`
   - `tools.status.get_service_status({ service })`
   - `tools.status.get_diagnostic_trace({ service })`
2. **서식 확인**: `.opencode/skills/incident-runbook/templates/postmortem.md`를 `read`로 읽어 필수 섹션을 확인한다.
3. **보안 준수**: `.env` 파일은 절대 읽지 않는다. 진단 로그의 자격 증명은 보안 플러그인이 자동 마스킹한다.
4. **보고서 저장**: 완성된 포스트모템은 반드시 `reports/<날짜>-<서비스>-postmortem.md` 경로에만 저장한다.
