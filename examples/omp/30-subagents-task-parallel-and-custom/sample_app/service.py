"""Sample billing service inspected by the bundled `scout` subagent."""


def calculate_invoice(subtotal: int, tax_rate: float = 0.1) -> dict[str, int]:
    tax = round(subtotal * tax_rate)
    return {"subtotal": subtotal, "tax": tax, "total": subtotal + tax}
