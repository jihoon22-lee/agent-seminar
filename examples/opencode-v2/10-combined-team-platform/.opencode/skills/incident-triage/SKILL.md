---
name: incident-triage
description: 장애 티켓을 조회하고 reports/ 폴더에 요약 보고서를 작성하는 절차. "장애 분석", "티켓 요약" 요청에 사용한다.
---
# 장애 분석 절차 (v2)

1. `execute` 도구로 `tools.tickets.list_open(...)`을 호출해 열려 있는 티켓을 가져온다.
2. 결과는 반드시 `reports/` 폴더 아래에만 Markdown 보고서로 저장한다.
3. 보고서 제목은 `[INCIDENT-REPORT]`로 시작한다.
