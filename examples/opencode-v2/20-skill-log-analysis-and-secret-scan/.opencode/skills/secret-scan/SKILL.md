---
name: secret-scan
description: 커밋이나 배포 전에 소스 코드·설정 파일에 하드코딩된 API 키, 비밀번호, 접속 URL 자격 증명, 개인 키 헤더가 섞였는지 검사한다. 사용자가 "시크릿 스캔", "비밀값 검사", "키 유출 확인", "커밋 전 보안 점검"을 요청할 때 사용한다.
---
# 시크릿 스캔 절차 ([SECRET-SCAN-SKILL-V2])

원본 파일을 `read`나 `cat`으로 직접 열면 민감한 값이 대화 컨텍스트와 세션 로그에 그대로 남는다.
반드시 번들된 스캐너 스크립트를 실행해 **마스킹된 탐지 결과만** 받아 해석한다.

## 1. 스캐너 실행

`shell` 도구로 아래 한 줄을 실행한다 (`<스킬 폴더>`는 `Base directory for this skill` 경로):

```bash
python3 <스킬 폴더>/scripts/scan_secrets.py --json <검사 대상 경로>
```

- 종료 코드 `0`: 탐지 0건 (안전)
- 종료 코드 `1`: 1건 이상 탐지 (정상 동작 — JSON 결과를 해석)
- 종료 코드 `2`: 잘못된 인자, 대상 없음, 또는 읽지 못한 파일·폴더가 있음 (결과가 불완전하므로 `errors`에 적힌 경로를 함께 보고)

## 2. 결과 분류 및 보고

1. **실제 시크릿 위험**: `known-token-prefix`, `hardcoded-credential`, `url-credentials`, `private-key-header`, `env-file`
2. **오탐 후보**: `high-entropy-string` 중 git SHA·빌드 해시일 가능성이 있는 항목은 `# secret-scan: ignore` 후보로 구분
3. **절대 금지**: 마스킹되지 않은 원문 값을 답변에 옮겨 적지 말 것 (`abc***(24 chars)` 형태만 인용)
4. **조치 순서**: 이미 외부에 노출됐다면 폐기·재발급이 최우선 → 환경 변수(`.env.example` + 시크릿 매니저)로 이전
