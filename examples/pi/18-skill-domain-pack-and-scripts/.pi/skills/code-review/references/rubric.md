# 코드 리뷰 심각도 기준표 (Rubric)

[RUBRIC-PI18]

| 심각도 | 머지 정책 | 대표 기준 |
|---|---|---|
| **치명 (Critical)** | 머지 차단 | 시크릿 하드코딩, SQL 인젝션, 경로 탐색(Path Traversal), PII/카드번호 평문 로깅, 결제 전 상태 커밋 |
| **주의 (Warning)** | 수정 권장 | 맨 `except: pass` 예외 삼킴, 타임아웃 누락, 리소스 미해제 |
| **제안 (Suggestion)** | 선택 반영 | 모호한 변수/함수명(`c`, `proc`), 단위 테스트 보강 제안 |

## 안전한 Python 수정 패턴
- SQL: `cur.execute("SELECT * FROM orders WHERE customer = ?", (customer,))`
- 경로 검증: `target = (base_dir / filename).resolve(); assert target.is_relative_to(base_dir.resolve())`
- 시크릿: `os.environ["PAYMENT_API_KEY"]`
