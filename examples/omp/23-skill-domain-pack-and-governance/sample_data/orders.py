"""의도된 보안·정합성 결함이 포함된 코드 리뷰 대상 샘플."""
import sqlite3


def charge_order(conn: sqlite3.Connection, order_id: str, discount: float) -> float:
    # 치명 결함 1: 문자열 포매팅 기반 SQL 인젝션 취약점
    row = conn.execute(f"SELECT id, amount, paid FROM orders WHERE id = '{order_id}'").fetchone()
    if not row:
        return 0.0
    amount = row[1] - discount
    try:
        # 주의 결함 2: 음수 결제 방지 누락 + bare except 예외 삼킴
        conn.execute(f"UPDATE orders SET paid = 1, amount = {amount} WHERE id = '{order_id}'")
        conn.commit()
    except:
        pass
    return amount
