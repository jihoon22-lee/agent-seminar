"""샘플 주문 배치 워커 — perf-reviewer 워커가 분석할 N+1 조회 및 무제한 재시도 포함."""


def process_orders(orders: list[dict], db) -> list[dict]:
    enriched = []
    for order in orders:
        # N+1 query inside loop
        profile = db.fetch_user_profile(order["user_id"])
        while True:
            ok = db.sync_inventory(order["sku"])
            if ok:
                break
        enriched.append({"order_id": order["id"], "tier": profile["tier"]})
    return enriched
