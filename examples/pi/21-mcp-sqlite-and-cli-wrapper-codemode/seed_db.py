#!/usr/bin/env python3
"""결정적 장애 티켓 SQLite DB 생성기 (Python 표준 라이브러리만 사용)."""
from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parent / "tickets.db"

SEED_TICKETS = [
    (
        1001, "2026-11-03 10:42:00", "payment", "SEV1", "open", "dev-a",
        "services/payment.py",
        "결제 게이트웨이 호출 행(hang)으로 워커 스레드 고갈 및 승인 전면 실패",
        "",
    ),
    (
        1002, "2026-11-03 11:15:00", "auth", "SEV2", "open", "dev-b",
        "services/auth.py",
        "세션 목록 조회 시 전체 테이블 풀스캔으로 DB CPU 95% 급등",
        "",
    ),
    (
        1003, "2026-11-02 18:30:00", "payment", "SEV2", "investigating", "dev-a",
        "services/payment.py",
        "외부 PG 오류 발생 시 예외가 삼켜져 원인 로그가 누락됨",
        "",
    ),
    (
        1004, "2026-11-01 09:20:00", "gateway", "SEV3", "resolved", "dev-c",
        "services/gateway.py",
        "헬스체크 경로 응답 헤더 누락 수정 완료",
        "응답 헤더 미들웨어 패치 배포 완료",
    ),
    (
        1005, "2026-10-30 14:10:00", "billing", "SEV4", "resolved", "dev-d",
        "services/gateway.py",
        "월간 정산 메일 제목 오타 수정",
        "템플릿 문구 수정 후 재발송 완료",
    ),
    (
        1006, "2026-10-29 22:05:00", "auth", "SEV3", "closed", "dev-b",
        "services/auth.py",
        "만료 토큰 정리 배치 지연 경고",
        "인덱스 추가 후 2초 내 완료 확인",
    ),
]


def seed_database(db_path: Path) -> int:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            CREATE TABLE tickets (
                id INTEGER PRIMARY KEY,
                created_at TEXT NOT NULL,
                service TEXT NOT NULL,
                severity TEXT NOT NULL,
                status TEXT NOT NULL,
                assignee TEXT NOT NULL,
                file_hint TEXT NOT NULL,
                title TEXT NOT NULL,
                resolution TEXT NOT NULL
            )
            """
        )
        conn.executemany(
            "INSERT INTO tickets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            SEED_TICKETS,
        )
        conn.commit()
        return len(SEED_TICKETS)
    finally:
        conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed deterministic incident ticket SQLite DB")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Output SQLite DB path")
    args = parser.parse_args()
    path = Path(args.db)
    count = seed_database(path)
    print(f"seeded {count} tickets -> {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
