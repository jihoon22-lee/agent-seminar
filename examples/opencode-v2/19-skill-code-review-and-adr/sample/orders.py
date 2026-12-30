"""주문 조회·영수증 내보내기·결제 처리 모듈 (V2-19 코드 리뷰 연습용 샘플 — 의도적 결함 6건 포함)."""
import sqlite3
from pathlib import Path

PAYMENT_API_KEY = "demo-hardcoded-payment-key-000"  # 결함 1: API 키 하드코딩
RECEIPT_DIR = Path("receipts")


def get_orders(conn, customer):
    c = conn.cursor()  # 결함 5: 의미 불명확한 변수명 c
    # 결함 2: SQL 인젝션 (f-string 문자열 조합)
    c.execute(f"SELECT id, total FROM orders WHERE customer = '{customer}'")
    return c.fetchall()


def export_receipt(filename, text, receipt_dir=None):
    base = Path(receipt_dir) if receipt_dir is not None else RECEIPT_DIR
    base.mkdir(parents=True, exist_ok=True)
    # 결함 3: 경로 탐색(Path Traversal) 검증 누락
    path = base / filename
    path.write_text(text, encoding="utf-8")
    return path


def proc(conn, order_id, card_number):  # 결함 5: 의미 불명확한 함수명 proc
    # 결함 4: 카드 번호 평문 print 로깅
    print("결제 시작:", order_id, card_number)
    try:
        # 결함 6a: 외부 결제 호출 전에 paid=1 먼저 커밋(정합성 오염)
        conn.execute("UPDATE orders SET paid = 1 WHERE id = ?", (order_id,))
        conn.commit()
        charge(card_number, PAYMENT_API_KEY)
    except:  # noqa: E722  # 결함 6b: 맨 except로 오류 삼킴
        pass


def charge(card_number, api_key):
    """외부 결제 게이트웨이 호출 시뮬레이션."""
    if not card_number or not api_key:
        raise RuntimeError("invalid payment params")
    return True


if __name__ == "__main__":
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE orders (id INTEGER, customer TEXT, total INTEGER, paid INTEGER DEFAULT 0)")
    db.execute("INSERT INTO orders (id, customer, total) VALUES (1, 'kim', 12000)")
    print(get_orders(db, "kim"))
