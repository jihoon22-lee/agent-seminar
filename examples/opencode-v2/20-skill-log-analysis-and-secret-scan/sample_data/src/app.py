"""올바른 환경 변수 사용 예시 — 시크릿 스캔 탐지 0건이어야 한다."""
import os


def get_payment_config() -> dict[str, str]:
    return {
        "api_key": os.environ["PAYMENT_API_KEY"],
        "db_url": os.environ["DATABASE_URL"],
    }
