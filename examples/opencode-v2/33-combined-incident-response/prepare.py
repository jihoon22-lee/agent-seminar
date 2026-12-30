"""장애 분석 실습용 SQLite 데이터베이스(incidents.db) 생성 스크립트."""
from __future__ import annotations

import pathlib
import sqlite3

HERE = pathlib.Path(__file__).resolve().parent
DB_PATH = HERE / "incidents.db"


def prepare(db_path: pathlib.Path = DB_PATH) -> pathlib.Path:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE alerts (
                id TEXT PRIMARY KEY,
                service TEXT NOT NULL,
                severity TEXT NOT NULL,
                status TEXT NOT NULL,
                fired_at TEXT NOT NULL,
                p99_ms INTEGER NOT NULL,
                summary TEXT NOT NULL
            );
            CREATE TABLE deploys (
                id TEXT PRIMARY KEY,
                service TEXT NOT NULL,
                version TEXT NOT NULL,
                deployed_at TEXT NOT NULL,
                author TEXT NOT NULL,
                change_note TEXT NOT NULL
            );
            """
        )
        conn.executemany(
            "INSERT INTO alerts VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                ("ALT-901", "payment", "P1", "firing", "2026-12-30T08:12:00Z", 11800, "결제 승인 DB 커넥션 풀 고갈 (대기 큐 420건)"),
                ("ALT-902", "payment", "P1", "firing", "2026-12-30T08:14:30Z", 12400, "카드사 웹훅 타임아웃 504 급증 (에러율 18.4%)"),
                ("ALT-903", "auth", "P2", "resolved", "2026-12-29T22:40:00Z", 640, "리프레시 토큰 Redis 캐시 미스 일시 증가"),
            ],
        )
        conn.executemany(
            "INSERT INTO deploys VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("DEP-41", "payment", "v3.12.0", "2026-12-30T08:05:00Z", "@kim-pay", "DB 커넥션 풀 max 40->8 축소 및 동기 재시도 3회 추가"),
                ("DEP-42", "payment", "v3.12.1-hotfix", "2026-12-30T08:40:00Z", "@park-sre", "커넥션 풀 max 24 임시 복구"),
                ("DEP-43", "auth", "v2.4.3", "2026-12-29T21:00:00Z", "@choi-auth", "JWT 키 로테이션 주기 단축"),
            ],
        )
        conn.commit()
    finally:
        conn.close()
    return db_path


if __name__ == "__main__":
    p = prepare()
    print(f"Prepared {p}")
