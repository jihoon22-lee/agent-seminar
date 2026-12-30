---
name: log-analysis
description: 대용량 서비스 로그에서 시간 창별 ERROR 급증 구간과 직전 WARN 전조를 번들 Python 스크립트(scripts/analyze_log.py)로 2단계 드릴다운 분석합니다. "장애 로그 분석", "에러 급증 원인" 요청에 사용합니다.
---
[SKILL-LOG-ANALYSIS-OMP23]

# 로그 분석 절차 (2단계 드릴다운)

1. 원시 로그 파일 전체를 `read`로 컨텍스트에 통째로 불러오지 마세요.
2. **1단계 전체 스캔**: `scripts/analyze_log.py <logfile> --window 5m --top 5`를 실행해 ERROR 급증 시간대와 상위 오류 패턴을 JSON으로 확보합니다.
3. **2단계 전조 드릴다운**: 급증 직전 5~10분 구간을 `--from`, `--to`, `--component`, `--window 1m` 옵션으로 좁혀 선행 WARN 패턴을 확인합니다.
4. 집계 수치(스크립트 출력)와 원인 해석(추론)을 구분해 보고서를 작성합니다.
