# OMP-23: 실전 도메인 스킬 팩(`.omp/skills` + `.agents/skills`)과 OMP 스킬 거버넌스

- **난이도**: ★★☆ · **모델**: 불필요(자동 검증은 `OmpSandbox` + `FakeLLM` + 번들 스크립트 실실행) · **기준**: omp/19.8.11

## 무엇을 보여 주나

실무 스킬은 단순한 지시문 한 장이 아니라 **절차(`SKILL.md`) + 기준표(`references/`) + 문서 양식(`templates/`) + 결정적 스크립트(`scripts/`)** 를 묶은 도메인 패키지입니다.
여기에 OMP `19.8.11`의 **세밀한 스킬 거버넌스(`skills.*` 설정 + CLI 플래그)** 를 결합해, 팀 공용 스킬과 프로젝트 스킬의 노출·차단·수동 전용화를 완전히 통제하는 패턴을 검증합니다.

### 1. 도메인 스킬 팩 4종 (이중 경로 탐색)

| 스킬 | 위치 | 동봉 자산 | 핵심 역할 |
| --- | --- | --- | --- |
| `code-review` | `.omp/skills/code-review/` | `references/rubric.md` | 심각도(치명/주의/제안) 기준 읽기 전용 리뷰 |
| `adr-writer` | `.omp/skills/adr-writer/` | `templates/adr.md` | 4자리 순번 ADR 신규 작성 (기존 ADR 불변) |
| `log-analysis` | `.omp/skills/log-analysis/` | `scripts/analyze_log.py` | 시간 창별 ERROR 급증(24건) + 직전 db WARN 전조(6건) JSON 집계 |
| `secret-scan` | `.agents/skills/secret-scan/` | `scripts/scan_secrets.py` | 마스킹 출력(`앞3글자***(N chars)`) + 종료 코드 `0`(깨끗)/`1`(탐지)/`2`(경로 오류·읽지 못한 파일이나 폴더) 계약 |

### 2. OMP 스킬 거버넌스 제어 수단

| 제어 수단 | 설정 / 플래그 | 동작 |
| --- | --- | --- |
| 차단 목록 | `skills.ignoredSkills` | 지정한 스킬을 탐색 및 노출에서 완전 제외 |
| 허용 목록 | `skills.includeSkills` | 글롭 패턴에 일치하는 스킬만 허용 (`code-*`, `log-*`) |
| 수동 전용 | `skills.manualSkills` | 시스템 프롬프트 자동 광고에서는 숨기되 `/skill:<name>` 명시 호출 시 본문 정상 확장 |
| 추가 경로 | `skills.customDirectories` | 저장소 외부 공용 스킬 디렉터리(`extra-team-skills/`)를 탐색 대상에 편입 |
| 세션 글롭 | `--skills <glob,...>` | 실행 단위 글롭 필터링 (`--skills "log-*,secret-*"`) |
| 완전 격리 | `--no-skills` / `--no-skills --skill <path>` | 자동 탐색을 끄고 필요한 단일 스킬 1개만 정밀 주입 |

## 파일 구성

```text
23-skill-domain-pack-and-governance/
├── README.md                               이 문서
├── check.py                                스크립트 결정성·거버넌스 5종·description 비교 11항목 검증
├── .omp/skills/
│   ├── code-review/{SKILL.md, references/rubric.md}
│   ├── adr-writer/{SKILL.md, templates/adr.md}
│   └── log-analysis/{SKILL.md, scripts/analyze_log.py}
├── .agents/skills/
│   └── secret-scan/{SKILL.md, scripts/scan_secrets.py}
├── extra-team-skills/
│   └── incident-triage/SKILL.md            skills.customDirectories 검증용 외부 공용 스킬
├── compare-descriptions/
│   ├── bad-glossary/SKILL.md               모호한 description ("팀 업무에 도움을 줍니다.")
│   └── good-glossary/SKILL.md              도메인 트리거 키워드('블루문', '팀 용어')가 포함된 description
└── sample_data/
    ├── orders.py                           코드 리뷰 대상 샘플
    ├── docs/adr/0001-use-sqlite.md         기존 ADR-0001
    ├── app.log                             10:35~10:39 db WARN 6건 + 10:40~10:55 ERROR 24건 급증 로그
    └── src/{clean_app.py, leaky_config.py, deploy.yml}
```

## 따라 하기

```bash
cd examples/omp/23-skill-domain-pack-and-governance

# 1. 번들 스크립트 단독 실행
python3 .omp/skills/log-analysis/scripts/analyze_log.py sample_data/app.log --window 5m --top 5
python3 .omp/skills/log-analysis/scripts/analyze_log.py sample_data/app.log \
  --from 2026-11-03T10:35:00 --to 2026-11-03T10:40:00 --component db --window 1m
python3 .agents/skills/secret-scan/scripts/scan_secrets.py --json sample_data/src

# 2. 시스템 프롬프트의 점진적 공개 결과 확인
omp render-system -p

# 3. CI/단일 목적 격리 로드 (--no-skills + --skill)
omp -p --no-skills --skill .agents/skills/secret-scan "/skill:secret-scan sample_data/src"

# 4. 전체 11개 항목 자동 검증
python3 check.py
```

## 주의할 점

1. **`omp render-system` vs 런타임 CLI 플래그**: `skills.ignoredSkills`, `skills.includeSkills`, `skills.manualSkills`, `skills.customDirectories` 같은 `config.yml` 설정은 `omp render-system -p`에도 즉시 반영됩니다. 반면 `--skills`와 `--skill` 플래그는 세션 실행(`omp -p ...`) 시점 필터이므로 `check.py`처럼 실제 실행 컨텍스트에서 검증해야 합니다.
2. **GitHub push protection 안전 규칙**: 저장소 픽스처(`sample_data/src/`)에는 실제 벤더 시크릿 접두어(`ghp_`, `AKIA`, 실제 PEM 키)를 커밋하지 않고 교육용 접두어(`FAKE_TOK_`, `DEMO_KEY_`)만 사용합니다. 벤더 패턴 검증은 `check.py`가 임시 샌드박스(`sb.root`)에서 런타임 문자열 조립으로 수행한 뒤 자동 삭제합니다.
3. **`skills.manualSkills`의 실무 용도**: 배포·DB 마이그레이션·시크릿 감사처럼 모델이 임의로 자동 선택하면 곤란한 고위험 스킬은 `manualSkills`에 등록해 두면 평소 컨텍스트 토큰을 쓰지 않으면서도 사용자가 `/skill:<name>`으로 명시 호출할 때만 정확히 활성화됩니다.
