"""환경 변수만 사용하는 깨끗한 애플리케이션 코드 (시크릿 탐지 0건)."""
import os


def get_runtime_config() -> dict[str, str]:
    return {
        "api_token": os.environ.get("APP_API_TOKEN", ""),
        "db_url": os.environ.get("DATABASE_URL", ""),
    }
