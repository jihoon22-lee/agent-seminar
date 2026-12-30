---
name: log-analysis
description: 대용량 애플리케이션 로그에서 에러 급증 구간, 상위 오류 패턴, 장애 직전 경고(WARN) 징후를 분석한다. 사용자가 "로그 분석", "에러 급증", "장애 원인", "app.log 확인"을 요청할 때 사용한다.
---
# 로그 분석 절차 ([LOG-ANALYSIS-SKILL-V2])

수천 줄짜리 원시 로그를 `read` 도구로 통째로 읽지 말고, 반드시 이 스킬에 번들된 파이썬 스크립트로 결정적 JSON 요약을 먼저 만든 뒤 해석한다.

## 1. 전체 요약 실행

`shell` 도구로 아래 한 줄을 실행한다 (`<스킬 폴더>`는 이 스킬 결과 하단의 `Base directory for this skill` 경로):

```bash
python3 <스킬 폴더>/scripts/summarize_log.py <로그 파일 경로> --window 5m --top 10
```

## 2. 급증 직전 구간 좁혀 보기

1단계 JSON의 `incidents`에 에러 급증 구간(`start`~`end`)이 나오면, **급증 시작 5분 전부터** 구간을 좁혀 전조 경고(WARN)를 확인한다:

```bash
python3 <스킬 폴더>/scripts/summarize_log.py <로그 파일 경로> --from <start-5m> --to <end> --window 1m --sample 10
```

특정 컴포넌트(`db`, `payment` 등)에 경고가 몰렸다면 `--component <이름>`으로 필터링해 재실행한다.

## 3. 보고 형식

1. **한 줄 요약**: 급증 구간, 총 ERROR 수, 핵심 컴포넌트와 상위 메시지(스크립트 JSON 수치 그대로 인용)
2. **타임라인**: 급증 직전 전조(WARN) → 급증 시작 → 피크 → 종료
3. **원인 가설**: 가능성이 높은 순서대로, 근거 수치와 함께 제시
4. **다음 확인 사항**: 운영자가 바로 점검할 대시보드·지표·설정
