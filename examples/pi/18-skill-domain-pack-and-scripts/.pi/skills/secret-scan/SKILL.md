---
name: secret-scan
description: 소스 코드와 설정 파일에서 하드코딩된 API 토큰, 비밀번호, URL 자격 증명, 개인 키 헤더를 마스킹 상태로 스캔한다. 사용자가 "시크릿 스캔", "키 유출 점검", "보안 비밀값 검사"를 요청할 때 사용한다.
---

# 시크릿 스캔 스킬

[SKILL-SECRET-SCAN-PI18]

## 원칙

의심 파일을 직접 `read`로 열면 원문 시크릿이 모델 컨텍스트와 세션 로그에 남습니다.
반드시 이 스킬 폴더의 `scripts/scan_secrets.py`를 `bash` 도구로 실행해 마스킹된 JSON 리포트만 수신하세요.

## 종료 코드 계약 (CI / Pre-commit 호환)

- `0`: 탐지 0건 (안전)
- `1`: 시크릿 1건 이상 탐지 (출력 JSON의 `findings` 확인; 셸에서 체이닝 시 `|| true` 또는 종료 코드 별도 분기)
- `2`: 대상 경로가 없거나 읽지 못한 파일·폴더가 있음 (결과가 불완전하므로 `errors`에 적힌 경로를 함께 보고)

## 실행 예시

```bash
python3 <skill-dir>/scripts/scan_secrets.py --json <target_dir_or_file>
```
