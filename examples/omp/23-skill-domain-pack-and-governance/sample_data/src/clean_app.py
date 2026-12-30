"""환경 변수만 사용하는 안전한 설정 모듈 (시크릿 스캔 탐지 0건, exit 0)."""
import os


def load_runtime_config() -> dict[str, str]:
    return {
        "database_url": os.environ.get("DATABASE_URL", ""),
        "service_token": os.environ.get("SERVICE_TOKEN", ""),
    }
