"""게이트웨이 서비스 샘플 모듈 — 정적 분석 결함 0건(정상 대조군)."""
from urllib.request import urlopen


def health_probe(url: str) -> int:
    try:
        with urlopen(url, timeout=3) as resp:
            return resp.status
    except OSError:
        return 503
