"""결정적 장애 티켓 SQLite DB 생성기 (테스트 시 반드시 sb.root 임시 경로로만 생성)."""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

SEED_TICKETS = [
    (1001, "payment", "SEV1", "open", "결제 승인 API 간헐적 타임아웃", "services/payment.py"),
    (1002, "billing", "SEV2", "open", "청구서 집계 쿼리 풀스캔 지연", "services/billing.py"),
    (1003, "gateway", "SEV3", "closed", "헬스체크 헤더 오타 수정", "services/gateway.py"),
    (1004, "payment", "SEV2", "closed", "환불 웹훅 재시도 백오프 조정", "services/payment.py"),
    (1005, "billing", "SEV3", "closed", "월말 정산 CSV 인코딩 통일", "services/billing.py"),
    (1006, "gateway", "SEV2", "resolved", "업스트림 커넥션 keep-alive 튜닝", "services/gateway.py"),
]


def seed_database(db_path: Path) -> int:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            CREATE TABLE tickets (
                id INTEGER PRIMARY KEY,
                service TEXT NOT NULL,
                severity TEXT NOT NULL,
                status TEXT NOT NULL,
                title TEXT NOT NULL,
                file_hint TEXT NOT NULL
            )
            """
        )
        conn.executemany(
            "INSERT INTO tickets (id, service, severity, status, title, file_hint) VALUES (?, ?, ?, ?, ?, ?)",
            SEED_TICKETS,
        )
        conn.commit()
    finally:
        conn.close()
    return len(SEED_TICKETS)


def main() -> None:
    ap = argparse.ArgumentParser(description="Seed deterministic incident tickets SQLite DB")
    ap.add_argument("db_path", type=Path)
    args = ap.parse_args()
    count = seed_database(args.db_path)
    print(f"Seeded {count} tickets into {args.db_path}")


if __name__ == "__main__":
    main()
