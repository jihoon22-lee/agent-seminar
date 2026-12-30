"""결제 서비스 샘플 (의도된 결함 2건: NO-TIMEOUT, BARE-EXCEPT)."""
import requests


def authorize_payment(url: str, amount: int) -> dict:
    try:
        resp = requests.post(url, json={"amount": amount})
        return resp.json()
    except:
        return {"ok": False}
