# ADR-0001: 로컬 주문 저장소로 SQLite 채택

- **상태**: Accepted
- **날짜**: 2026-09-15

## 1. 맥락 (Context)
프로토타입 단계에서 외부 DB 인프라 없이 단일 노드 주문 내역을 저장해야 한다.

## 2. 결정 (Decision)
Python 표준 라이브러리 `sqlite3`를 사용해 로컬 파일 DB에 주문을 저장한다.

## 3. 검토한 대안 (Alternatives Considered)
PostgreSQL은 초기 배포 복잡도가 높아 1단계에서는 보류한다.

## 4. 결과 및 트레이드오프 (Consequences)
로컬 실행과 테스트가 단순해지지만 동시 쓰기 확장성은 추후 전환이 필요하다.
