"""샘플 설정 파일 — 교육용 가짜 토큰·플레이스홀더·오탐 후보를 함께 포함한다."""

# 1. 가짜 토큰 접두어 (탐지 대상)
PAYMENT_TOKEN = "FAKE_TOK_9a8b7c6d5e4f3a2b1c0d"

# 2. 하드코딩 비밀번호 (탐지 대상)
DB_PASSWORD = "dummy-prod-pass-49281"

# 3. 오탐 후보: 40자리 16진수 git SHA / 빌드 해시 (high-entropy-string)
BUILD_COMMIT_SHA = "4a3f9c8e1b7d2056a94e3f81c2b7d0e5a6194c82"

# 4. 플레이스홀더 (검사 제외)
SMTP_PASSWORD = "changeme"

# 5. 명시적 무시 주석 (검사 제외)
LEGACY_API_KEY = "DEMO_KEY_ignored_intentionally_999"  # secret-scan: ignore
