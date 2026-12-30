"""게이트웨이 서비스 샘플 (결함 0건)."""
import requests


def ping_upstream(url: str) -> int:
    try:
        resp = requests.get(url, timeout=3.0)
        return resp.status_code
    except requests.RequestException:
        return 503
