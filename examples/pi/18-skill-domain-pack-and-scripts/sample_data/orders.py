"""의도된 보안·정합성 결함이 포함된 주문·결제 모듈 (코드 리뷰 연습용)."""
import pathlib
import sqlite3

PAYMENT_API_KEY = "FAKE_PAY_KEY_for_code_review_demo"


def get_orders(conn: sqlite3.Connection, customer: str) -> list[tuple]:
    # 결함: SQL 인젝션 취약점 (f-string 직접 조합)
    return conn.execute(f"SELECT id, amount, paid FROM orders WHERE customer = '{customer}'").fetchall()


def export_receipt(base_dir: pathlib.Path, filename: str, text: str) -> pathlib.Path:
    # 결함: 경로 탐색(Path Traversal) 검증 누락
    dest = base_dir / filename
    dest.write_text(text, encoding="utf-8")
    return dest


def proc(c: sqlite3.Connection, order_id: int, card_no: str, charge_fn) -> bool:
    # 결함: 카드번호 평문 로깅 + 결제 전 커밋 + 맨 except: pass
    print(f"Charging card={card_no} for order={order_id}")
    c.execute("UPDATE orders SET paid = 1 WHERE id = ?", (order_id,))
    c.commit()
    try:
        charge_fn(order_id, PAYMENT_API_KEY)
        return True
    except Exception:
        pass
    return False
