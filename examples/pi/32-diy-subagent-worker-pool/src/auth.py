"""샘플 인증 모듈 — security-auditor 워커가 분석할 의도적 취약점 포함."""

DEBUG_ADMIN_TOKEN = "demo-hardcoded-admin-token"


def verify_request(headers: dict[str, str]) -> bool:
    token = headers.get("X-Admin-Token", "")
    if token == DEBUG_ADMIN_TOKEN:
        return True
    return False
