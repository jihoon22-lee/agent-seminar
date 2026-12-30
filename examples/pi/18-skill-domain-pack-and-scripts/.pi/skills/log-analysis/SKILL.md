---
name: log-analysis
description: 대용량 애플리케이션 로그에서 시간 창별 에러 급증 구간과 전조 경고를 결정적 Python 스크립트로 집계·분석한다. 사용자가 "로그 분석", "장애 타임라인", "에러 급증 원인"을 요청할 때 사용한다.
---

# 로그 분석 스킬

[SKILL-LOG-ANALYSIS-PI18]

## 원칙

원시 로그 전체를 `read`로 통째로 컨텍스트에 올리지 않는다. 이 스킬 폴더의 `scripts/analyze_log.py`를 `bash` 도구로 실행해 JSON 요약만 받아 해석한다.

## 절차

1. 1차 전체 요약(5분 창):
   ```bash
   python3 <skill-dir>/scripts/analyze_log.py <logfile> --window 5m --top 10
   ```
2. `incidents`에 급증 구간이 나오면, 급증 **직전 5분**을 1분 창과 컴포넌트 필터로 드릴다운해 전조 WARN을 확인한다:
   ```bash
   python3 <skill-dir>/scripts/analyze_log.py <logfile> --from <start> --to <end> --component db --window 1m
   ```
3. 타임라인, 전조 신호, 영향 컴포넌트를 근거 수치와 함께 보고한다.
