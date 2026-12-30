# 팀 코드 리뷰 심각도 기준표 (Severity Rubric)

[RUBRIC-V2-SEVERITY]

이 문서는 `code-review` 스킬이 심각도 등급과 머지 가능 여부를 일관되게 판정하기 위한 기준표다.

## 심각도 등급 및 머지 게이트

| 등급 | 판정 기준 | 머지 게이트 | 대응 기한 |
| --- | --- | --- | --- |
| **치명** | SQL 인젝션, 경로 탐색, 시크릿 하드코딩, 민감정보(카드번호·토큰) 평문 노출, 결제/재고 데이터 오염 | **머지 차단(Blocker)** — 수정 전 승인 불가 | 즉시 수정 |
| **주의** | `except: pass` 예외 삼킴, 핵심 경로 테스트 부재, 리소스 미해제, 비구조화 `print` 로깅 | **조건부 머지** — 수정하거나 추적 이슈 링크 필수 | 스프린트 내 |
| **제안** | 불명확한 변수·함수명(`proc`, `c`), 가독성 개선, 사소한 리팩터링 | **선택(Non-blocking)** | 작성자 재량 |

## Python 보안 결함 표준 수정 패턴

- **SQL 인젝션**: `cursor.execute("SELECT id, total FROM orders WHERE customer = ?", (customer,))`
- **경로 탐색**:
  ```python
  base = RECEIPT_DIR.resolve()
  target = (base / filename).resolve()
  if not target.is_relative_to(base):
      raise ValueError("Invalid receipt path")
  ```
- **결제 원자성**: 외부 `charge()` 성공을 확인한 뒤 `UPDATE orders SET paid = 1` 및 `conn.commit()`을 수행하고, 실패 시 `conn.rollback()`한다.
- **시크릿 분리**: `os.environ["PAYMENT_API_KEY"]`로 주입하며 저장소에 한 번 커밋된 키는 즉시 회전(rotate)한다.
