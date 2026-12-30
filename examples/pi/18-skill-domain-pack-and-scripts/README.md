# PI-18: 실전 도메인 스킬 팩(`references/`·`templates/`·`scripts/`)과 `description` 설계

- **난이도**: ★★☆ · **모델**: 불필요(자동 검증은 `FakeLLM` + 번들 스크립트 실실행) · **기준**: pi `1.11.0`

## 목적

스킬은 `SKILL.md` 한 장짜리 텍스트가 아니라 **절차(`SKILL.md`) + 상세 기준표(`references/`) + 문서 양식(`templates/`) + 결정적 실행 스크립트(`scripts/`)**를 묶어 배포하는 도메인 패키지입니다.

이 예제는 실무에서 바로 재사용할 수 있는 4종 도메인 스킬 팩을 Pi 1.11.0 환경으로 구축하고, 다음 핵심 메커니즘을 검증합니다.

1. **점진적 공개(Progressive Disclosure)**: 시작 시 4개 스킬의 `name`·`description`·`SKILL.md` 경로만 시스템 프롬프트에 광고되고, 본문과 동봉 자료는 호출 전까지 컨텍스트를 차지하지 않음
2. **참조·템플릿 분리 (`code-review`, `adr-writer`)**: `/skill:code-review`와 `/skill:adr-writer`로 스킬을 명시 로드한 뒤 동봉된 `references/rubric.md`와 `templates/adr.md`를 `read`로 필요한 시점에만 열람
3. **결정적 Python 번들 스크립트 (`log-analysis`, `secret-scan`)**:
   - `analyze_log.py`: 원시 로그를 통째로 읽지 않고 시간 창별 ERROR 급증(10:40~10:55, 26건)과 직전 전조 WARN(10:35~10:40, db 6건)을 JSON으로 요약
   - `scan_secrets.py`: 토큰·비밀번호·URL 자격 증명·개인 키 헤더를 스캔하되 **앞 3글자 + 길이(`FAK***(29 chars)`)로 마스킹**하고 CI 호환 종료 코드(`0` 깨끗 / `1` 탐지 / `2` 오류·읽지 못한 파일)를 반환. JSON의 따옴표로 감싼 키와 YAML·`.env`의 따옴표 없는 값도 찾음
4. **CLI 스킬 필터링 (`--no-skills`, `--skill <path>`)**: 자동 탐색을 끄고 특정 스킬 디렉터리 1개만 정밀 주입하는 패턴
5. **나쁜 `description` vs 좋은 `description` 비교**: 1턴 모델 시야에 실제 도메인 트리거 키워드(`블루문`, `팀 용어`)가 노출되는지 직접 비교

## 파일 구성

```text
18-skill-domain-pack-and-scripts/
├── README.md                                       이 문서
├── check.py                                        스크립트 결정성·스킬 탐지·명시 호출·--no-skills·description 11항목 검증
├── compare-descriptions/
│   ├── bad-glossary/SKILL.md                       모호한 description ("팀 업무에 도움을 줍니다.")
│   └── good-glossary/SKILL.md                      구체적 description (무엇 + 언제 + 한국어 트리거 키워드)
├── sample_data/
│   ├── orders.py                                   의도된 보안·정합성 결함이 심어진 리뷰 대상 파일
│   ├── docs/adr/0001-use-sqlite.md                 기존 ADR (다음 번호 0002 기준)
│   ├── app.log                                     10:35~10:39 db WARN 전조 + 10:40~10:55 ERROR 26건 급증 로그
│   └── src/
│       ├── clean_app.py                            os.environ만 사용하는 정상 코드 (탐지 0건, exit 0)
│       ├── leaky_config.py                         가짜 토큰·비밀번호·changeme·# secret-scan: ignore
│       └── deploy.yml                              DB URL 자격 증명·가짜 CI 키·가짜 개인 키 헤더
└── .pi/skills/
    ├── code-review/
    │   ├── SKILL.md                                5대 리뷰 절차 + 읽기 전용 규칙
    │   └── references/rubric.md                    치명/주의/제안 심각도 기준표
    ├── adr-writer/
    │   ├── SKILL.md                                번호 자동 증가 + 기존 ADR 불변 규칙
    │   └── templates/adr.md                        표준 ADR 4섹션 양식
    ├── log-analysis/
    │   ├── SKILL.md                                2단계 드릴다운 로그 분석 절차
    │   └── scripts/analyze_log.py                  스트리밍 시간 창 집계·급증 탐지 스크립트
    └── secret-scan/
        ├── SKILL.md                                마스킹 스캔 절차 + 종료 코드 0/1/2 계약
        └── scripts/scan_secrets.py                 규칙 기반 마스킹 시크릿 스캐너
```

## 검증 명령

### 1. 자동 검증 실행 (권장, 모델 불필요)

```bash
python3 examples/pi/18-skill-domain-pack-and-scripts/check.py
# 또는 통합 러너:
python3 tools/run_checks.py 18-skill-domain-pack-and-scripts
```

### 2. 번들 스크립트 단독 실행

```bash
cd examples/pi/18-skill-domain-pack-and-scripts

# 1) 5분 창 전체 요약 (10:40~10:55 ERROR 26건 급증 탐지)
python3 .pi/skills/log-analysis/scripts/analyze_log.py sample_data/app.log --window 5m --top 5

# 2) 직전 5분 db 컴포넌트 1분 창 드릴다운 (커넥션 풀 포화 WARN 6건)
python3 .pi/skills/log-analysis/scripts/analyze_log.py sample_data/app.log \
  --from 2026-11-03T10:35:00 --to 2026-11-03T10:40:00 --component db --window 1m

# 3) 마스킹 시크릿 스캔 (탐지 시 exit 1, 깨끗하면 exit 0)
python3 .pi/skills/secret-scan/scripts/scan_secrets.py --json sample_data/src
python3 .pi/skills/secret-scan/scripts/scan_secrets.py --json sample_data/src/clean_app.py
```

### 3. Pi CLI에서 특정 스킬만 격리 로드하기

```bash
cd examples/pi/18-skill-domain-pack-and-scripts
pi --approve --no-skills --skill .pi/skills/secret-scan -p "/skill:secret-scan sample_data/src"
```

## 핵심 포인트

- **Pi의 스킬 로딩 방식**: Pi는 전용 `skill` 도구 대신 시스템 프롬프트에 각 스킬의 `name`·`description`·파일 경로를 광고합니다. 자동 선택 시 모델이 기본 `read` 도구로 `SKILL.md`를 읽으며, 사용자가 확실히 강제할 때는 `/skill:<name> [인자]` 슬래시 명령을 사용합니다.
- **역할 분담 원칙**: "셀 수 있고 정규식으로 판정할 수 있는 집계·스캔"은 결정적 Python 스크립트(`scripts/`)가 처리하고, "원인 해석·우선순위 제안·ADR 서술"은 모델이 처리합니다.
- **`--no-skills` + `--skill <path>` 조합**: CI나 단일 목적 배치 작업에서는 `--no-skills`로 자동 탐색을 끄고 필요한 스킬 폴더만 `--skill`로 명시 지정해 프롬프트 오염과 오호출을 막습니다.
- **`description` 없는 `SKILL.md`의 처리**: Agent Skills 명세에 따라 `description` 필드가 비어 있거나 누락된 스킬은 Pi가 프로세스를 중단하지 않고 로드 대상에서 조용히 제외합니다.

## 주의할 점

1. **GitHub push protection 주의**: 테스트 픽스처에 실제 벤더 접두어(`ghp_...`, `AKIA...`, `sk-...`) 완성본을 커밋하지 마세요. 저장소 픽스처에는 `FAKE_TOK_...` 같은 교육용 접두어를 쓰고, 벤더 패턴 매칭은 `check.py`처럼 임시 샌드박스에서 런타임 문자열 조립으로 검증하세요.
2. **종료 코드 `1`과 셸 명령 체이닝**: `scan_secrets.py`는 시크릿 발견 시 의도적으로 종료 코드 `1`을 반환합니다. 모델이 JSON 결과를 정상 오류와 구분해 읽을 수 있도록 `SKILL.md`에 종료 코드 `0`/`1`/`2` 계약을 명시해 두어야 합니다.
3. **마스킹과 직접 `read`의 경계**: `scan_secrets.py`가 마스킹해 주더라도 모델이 의심 파일을 직접 `read`하면 원문이 대화에 노출됩니다. 운영 환경에서는 `PI-07`/`PI-12`/`PI-17`의 전역 보안 확장(`.env` 차단 + `tool_result` 마스킹)을 함께 배치하세요.
4. **좋은 `description`의 3요소**: ① 무엇을 하는지 ② 언제 적용하는지 ③ 사용자가 실제 입력할 고유 용어·트리거 표현을 `description`에 압축해 넣어야 점진적 공개 단계에서 모델이 정확히 선택합니다.
