# V2-20: 스크립트 번들 스킬 — 로그 분석(`log-analysis`) & 시크릿 스캔(`secret-scan`)

- **난이도**: ★★☆ · **모델**: 불필요 (`check.py` 가짜 LLM 검증) · **기준**: opencode v2.6.7

## 목적

스킬은 자연어 지침(`SKILL.md`)만 담는 문서가 아니라 **결정적 파이썬 스크립트(`scripts/`)를 같은 폴더에 묶어 배포하는 실행 패키지**입니다.
이 예제는 실무에서 가장 효과가 큰 두 가지 스크립트 번들 스킬을 OpenCode v2.6.7 환경에 맞게 구현하고 검증합니다.

1. **`log-analysis` + `scripts/summarize_log.py`**: 원시 로그를 통째로 읽지 않고 스트리밍 집계·메시지 정규화·시간 창별 ERROR 급증 탐지를 수행해 작은 JSON 요약만 모델에 전달합니다.
2. **`secret-scan` + `scripts/scan_secrets.py`**: 정규식·URL 자격 증명·개인 키 헤더·섀넌 엔트로피 규칙으로 비밀값을 스캔하되, **값의 앞 3글자와 길이만 남기고 마스킹**해 모델 컨텍스트와 세션 로그에 원문 시크릿이 남지 않게 합니다.

> **핵심 원칙**: "셀 수 있고 규칙으로 판정할 수 있는 일은 코드(스크립트)가, 맥락 해석과 조치 우선순위 판단은 모델이" 담당합니다.

## v1 대비 변화 & 핵심 개념

| 항목 | OpenCode v1 (S3a / S3c) | OpenCode v2.6.7 (V2-20) |
|---|---|---|
| 스킬 호출 인자 | `skill({ name: "log-analysis" })` | `skill({ id: "log-analysis" })` |
| 셸 실행 도구 이름 | `bash` | `shell` |
| `<available_skills>` 형식 | `<name>`, `<description>`, `<location>` | `<id>`, `<name>`, `<description>` (`<location>` 제거) |
| 기준 경로 전달 | 스킬 본문 결과에 `Base directory for this skill: <절대경로>` 첨부 | 동일하게 `Base directory for this skill: <절대경로>` 첨부 |
| 첫 실행 플러그인 설치 | `.opencode/`가 있으면 npm 자동 설치 시도 | `@opencode/plugin` 내장 — 폐쇄망에서도 즉시 기동 |

## 파일 구성

```text
20-skill-log-analysis-and-secret-scan/
├── README.md
├── check.py                                       # 10개 항목 자동 검증 (CLI 결정성 + opencode v2 E2E)
├── .opencode/skills/
│   ├── log-analysis/
│   │   ├── SKILL.md                               # 로그 분석 절차 및 2단계 드릴다운 지침
│   │   └── scripts/summarize_log.py               # 스트리밍 로그 집계·급증 탐지 (표준 라이브러리)
│   └── secret-scan/
│       ├── SKILL.md                               # 시크릿 스캔 실행·오탐 분류·마스킹 보고 지침
│       └── scripts/scan_secrets.py                # 규칙·엔트로피 스캐너 + 값 마스킹 (표준 라이브러리)
└── sample_data/
    ├── app.log                                    # 10:40~10:55 payment 타임아웃 급증 + 10:35~10:39 db WARN 전조
    └── src/
        ├── app.py                                 # 정상 코드 (os.environ 사용 — 탐지 0건)
        ├── config.py                              # 가짜 토큰, 하드코딩 비밀번호, 40자리 SHA(오탐 후보), ignore 주석
        ├── deploy.yml                             # DB URL 내 비밀번호 + 가짜 CI 토큰
        └── notes.md                               # 교육용 가짜 개인 키 헤더
```

## 실행 방법

### 1. 번들 스크립트 단독 실행 (모델 불필요)

```bash
cd examples/opencode-v2/20-skill-log-analysis-and-secret-scan

# 전체 5분 창 요약 (10:40~10:55 ERROR 44건 급증 탐지)
python3 .opencode/skills/log-analysis/scripts/summarize_log.py sample_data/app.log --window 5m --top 10

# 급증 직전 5분(10:35~10:40) db 컴포넌트 드릴다운 (커넥션 풀 포화 WARN 8건 확인)
python3 .opencode/skills/log-analysis/scripts/summarize_log.py sample_data/app.log \
  --from 2026-11-03T10:35:00 --to 2026-11-03T10:40:00 --component db --window 1m --sample 10

# 시크릿 스캔 (JSON 출력, 탐지 시 exit 1)
python3 .opencode/skills/secret-scan/scripts/scan_secrets.py --json sample_data/src
```

### 2. 자동 검증 실행 (`opencode v2.6.7` 실 바이너리 + `FakeLLM`)

```bash
python3 examples/opencode-v2/20-skill-log-analysis-and-secret-scan/check.py
```

### 3. 실제 모델과 대화형으로 써 보기

```bash
cd examples/opencode-v2/20-skill-log-analysis-and-secret-scan
opencode run --auto "log-analysis 스킬로 sample_data/app.log 장애 원인을 분석하고, secret-scan 스킬로 sample_data/src를 점검해줘."
```

## 기대 결과

1. **초기 프롬프트 점진적 공개**: 첫 모델 요청의 `<available_skills>`에는 `log-analysis`와 `secret-scan`의 `<id>`, `<name>`, `<description>`만 들어가며 본문 마커(`[LOG-ANALYSIS-SKILL-V2]`, `[SECRET-SCAN-SKILL-V2]`)는 포함되지 않습니다.
2. **로그 분석 요약**: `summarize_log.py`가 `2026-11-03T10:40:00~2026-11-03T10:55:00` 구간의 ERROR 44건(`payment` 32건, `db` 12건)을 탐지하고, 직전 `10:35~10:40` 드릴다운에서 `db` 커넥션 풀 포화(`82%~98%`) WARN 8건을 포착합니다.
3. **시크릿 스캔 마스킹**: `scan_secrets.py --json sample_data/src`는 `finding_count: 6`, 종료 코드 `1`을 반환하며 `changeme` 플레이스홀더와 `# secret-scan: ignore` 줄은 건너뜁니다. 모든 탐지 값은 `FAK***(29 chars)` 형태로 마스킹되고, 한 줄에 여러 개가 있으면 발췌문에서 모두 가려져 모델에게 전달되는 도구 결과에 원문 비밀값이 단 한 글자도 포함되지 않습니다.

```text
[PASS] summarize_log.py 직접 실행이 exit 0으로 유효 JSON 반환
[PASS] summarize_log.py가 10:40~10:55 에러 급증 구간(ERROR 44건: payment 32 + db 12)을 결정적으로 탐지
...
== 11 checks, 0 failed, 0 warnings
```

## 실전 함정 및 주의사항

- **GitHub push protection 주의**: 테스트용이라도 실제 벤더 접두어(`ghp_...`, `AKIA...`, `sk-...`)가 완성된 문자열을 저장소에 커밋하면 푸시가 차단됩니다. 저장소 픽스처에는 `FAKE_TOK_...` 같은 명백한 교육용 접두어를 쓰고, 실제 벤더 접두어 매칭 테스트는 `check.py`처럼 임시 샌드박스에서 런타임 문자열 조립으로 검증하세요.
- **마스킹의 경계**: `scan_secrets.py` 출력은 마스킹되지만, 모델이 `read` 도구로 `.env`나 `config.py`를 직접 열어 버리면 원문이 대화에 유출됩니다. 운영 저장소에서는 `V2-07` / `V2-12`처럼 `permissions` 또는 플러그인(`execute.before` 차단 + `execute.after` 출력 마스킹)을 함께 걸어 이중 방어하세요.
- **종료 코드 2는 "깨끗함"이 아님**: 권한 문제로 읽지 못한 파일이나 폴더가 있으면 탐지 여부와 관계없이 `2`로 끝나고 JSON의 `errors`에 경로가 남습니다. 이때 `finding_count: 0`을 안전하다는 뜻으로 읽으면 안 됩니다.
- **종료 코드 1과 셸 체이닝**: `scan_secrets.py`는 시크릿 발견 시 의도적으로 종료 코드 `1`을 반환합니다(CI/pre-commit 연동 표준). 에이전트 스크립트에서 실패와 구분해 JSON을 읽으려면 `SKILL.md`에 종료 코드 `0/1/2`의 의미를 명확히 적어 두어야 합니다.
- **상대 경로 기준**: 스크립트는 `.opencode/skills/<id>/scripts/`에 있지만 `shell` 도구의 작업 디렉터리(`cwd`)는 프로젝트 루트입니다. 스크립트 경로는 `Base directory for this skill` 기준 절대 경로로, 분석 대상 파일 경로는 프로젝트 루트 기준으로 넘겨야 합니다.
