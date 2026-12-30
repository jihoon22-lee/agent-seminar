"""인증 서비스 샘플 모듈 — 의도적 안티패턴 2건(SELECT-STAR, TODO-FIXME) 포함."""


def fetch_active_sessions(conn) -> list:
    # TODO: 페이지네이션 및 만료 인덱스 조건 추가 필요
    return conn.execute("SELECT * FROM user_sessions WHERE active = 1").fetchall()
