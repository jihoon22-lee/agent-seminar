"""결제 서비스 샘플 모듈 — 의도적 안티패턴 2건(NO-TIMEOUT, BARE-EXCEPT) 포함."""
from urllib.request import urlopen


def charge_gateway(endpoint: str) -> str:
    try:
        # 의도적 결함: timeout 인자 누락
        with urlopen(endpoint) as resp:
            return resp.read().decode("utf-8")
    except:  # 의도적 결함: bare except로 예외 원인 은폐
        return "ERROR"
