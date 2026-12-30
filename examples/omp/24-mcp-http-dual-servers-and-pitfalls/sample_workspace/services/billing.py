"""청구서 서비스 샘플 (의도된 결함 2건: SELECT-STAR, TODO-FIXME)."""


def list_all_invoices(conn) -> list:
    # TODO: 페이지네이션과 컬럼 명시로 교체 필요
    return conn.execute("SELECT * FROM invoices").fetchall()
