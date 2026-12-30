"""Billing fixture for OMP-17 AST search & structural rewrite tests."""

# legacy_charge(comment_user, 999) -- 주석 안의 구 호출은 AST 매칭에서 제외되어야 함
DOC_HINT = "Do not call legacy_charge(doc_user, 0) directly"


def charge_v2(user: str, amount: int) -> dict[str, object]:
    return {"user": user, "amount": amount, "version": 2}


def legacy_charge(user: str, amount: int) -> dict[str, object]:
    return {"user": user, "amount": amount, "version": 1}


def process_batch(primary_user: str, bonus: int) -> list[dict[str, object]]:
    first = legacy_charge(primary_user, 1500)
    second = legacy_charge("guest", 200 + bonus)
    return [first, second]
