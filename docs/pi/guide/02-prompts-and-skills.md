# 2. 프롬프트 템플릿, `@file` 첨부, `registerFlag`와 도메인 스킬 팩

이 문서는 코드 한 줄 없이 재사용 슬래시 명령을 만드는 **Prompt Templates(`.pi/prompts/*.md`)**, CLI **`@file` 첨부**와 그 엣지 케이스, 확장 커스텀 CLI 플래그(**`pi.registerFlag`**)의 1차 파싱 함정, 그리고 Agent Skills 표준을 정식 지원하는 **점진적 공개(Progressive Disclosure) 도메인 스킬 팩**까지 `pi 1.11.0`의 지식·절차 자동화 계층을 완전히 해부합니다.
모든 문법과 동작은 실제 **pi 1.11.0** 바이너리에서 직접 검증했습니다.

관련 예제: [PI-03 프롬프트 템플릿 기본](../../../examples/pi/03-prompt-templates/) · [PI-04 스킬 탐지·`disable-model-invocation`](../../../examples/pi/04-skills-and-manual/) · [PI-18 도메인 스킬 팩·스크립트·`description`](../../../examples/pi/18-skill-domain-pack-and-scripts/) · [PI-19 고급 템플릿·`@file`·`registerFlag`](../../../examples/pi/19-prompt-templates-and-at-files/)

---

## 프롬프트 템플릿 (`.pi/prompts/*.md`)

팀이 반복적으로 요청하는 리뷰·장애 보고서·릴리스 점검처럼 **절차가 고정되어 있고 인자 몇 개만 바뀌는 작업**에는 확장 코드도, 거대한 스킬 폴더도 필요 없습니다. `.pi/prompts/<이름>.md` 파일 한 장이 즉시 `/<이름>` 슬래시 명령이 됩니다([PI-03](../../../examples/pi/03-prompt-templates/), [PI-19](../../../examples/pi/19-prompt-templates-and-at-files/)).

```markdown
---
description: 릴리스 사전 점검 프롬프트 (서비스명, 환경, 점검 항목)
argument-hint: "[service] [env] [checks...]"
---
다음 릴리스 사전 점검을 수행하세요.
- 대상 서비스: ${1:-core-api}
- 대상 환경: ${2:-staging}
- 핵심 구간 2개: ${@:2:2}
- 추가 체크리스트: ${@:3}
- 원본 인자 전체: ${@:-none}
```

### 인자 치환 문법 완전표 (`PI-03` · `PI-19` 실증)

입력 예시: `/release-check "payment \"v2\" api" prod latency security rollback`

| 문법 | 동작 | 위 입력 기준 치환 결과 |
|---|---|---|
| `$1`, `$2` | 1번, 2번 위치 인자 (따옴표 해제, `\"` 이스케이프 복원) | `$1` = `payment "v2" api`, `$2` = `prod` |
| `${1:-core-api}` | 1번 인자가 비었거나 생략된 경우 기본값 적용 | 인자 생략 시 `core-api` |
| `${2:-staging}` | 2번 인자가 생략된 경우 기본값 적용 | 인자 생략 시 `staging` |
| `${@:2:2}` | 2번 인자부터 **정확히 2개** 범위 슬라이스 | `prod latency` |
| `${@:3}` | 3번 인자부터 끝까지 나머지 인자 결합 | `latency security rollback` |
| `$@` / `$ARGUMENTS` | 전체 인자 결합 문자열 | 전체 인자 문자열 |
| `${@:-none}` | 전체 인자가 비었을 때 기본값 | 인자 생략 시 `none` |

### 중첩 디렉터리 탐색 규칙과 선택 로드 (`PI-19`)

실무에서 프롬프트가 수십 개로 늘어나면 `.pi/prompts/security/incident.md`처럼 폴더로 분류하고 싶어집니다. 이때 `pi 1.11.0`의 중요한 규칙을 알아야 합니다.

1. **기본 스캔은 직계 파일만**: `.pi/prompts/*.md`만 자동 발견되며, 하위 폴더(`.pi/prompts/security/incident.md`)는 기본 설정에서 **무시**됩니다.
2. **하위 폴더 활성화 방법**: `.pi/settings.json`의 `"prompts"` 배열에 상대 경로를 명시하거나 CLI `--prompt-template`로 지정합니다.
   ```json
   // .pi/settings.json (PI-19 실증)
   {
     "prompts": ["prompts/security"]
   }
   ```
3. **명령 이름은 항상 파일 스템(stem) 기준**: `.pi/prompts/security/incident.md`가 로드될 때 명령 이름은 `/security/incident`가 아니라 **`/incident`**로 등록됩니다. 따라서 여러 폴더에 같은 파일명을 두지 않도록 명명 규칙을 관리하세요.
4. **`--no-prompt-templates` (`-np`) + `--prompt-template <path>` 격리 로드**: CI 파이프라인에서 프로젝트 기본 템플릿을 모두 끄고 외부 핫픽스 템플릿 1개만 정확히 로드할 수 있습니다.
   ```bash
   pi --approve --no-prompt-templates --prompt-template ./extra-prompts/hotfix.md \
     -p "/hotfix INC-404 결제 타임아웃 패치"
   ```

### 실전 프롬프트 템플릿 레시피 2종 (`PI-03` · `PI-34`)

```markdown
<!-- .pi/prompts/review.md (PI-03): 기본값 + 나머지 인자 조합 -->
---
description: 변경된 코드의 리뷰 포인트를 점검한다
argument-hint: "[focus] [extra...]"
---
현재 작업 디렉터리의 변경 사항을 리뷰해 주세요.
- 핵심 관점: ${1:-정확성, 보안, 오류 처리}
- 추가 지시 사항: ${@:2}
결과는 치명 / 주의 / 제안 3단계로 정리해 주세요.
```

```markdown
<!-- .pi/prompts/postmortem.md (PI-34): 장애 번호와 서비스명을 인자로 받는 운영 포스트모템 -->
---
description: 장애 티켓과 대상 서비스를 받아 트리아지·포스트모템을 생성한다
argument-hint: "<incident_id> <service>"
---
장애 **$1** (대상 서비스: **$2**)에 대해 `incident-triage` 스킬 절차에 따라
에러 로그·메트릭·트레이스를 상관 분석하고, 원인·영향 범위·즉시 조치·재발 방지 대책을 작성하세요.
```

---

## CLI `@file` 첨부 주입과 엣지 케이스 (`PI-19`)

반복적인 `read` 도구 왕복을 줄이려면 CLI 인자에 **`@<경로>`**를 붙여 첫 사용자 메시지에 파일 본문을 바로 첨부할 수 있습니다.

```bash
pi --approve @attachments/spec.md @attachments/metrics.json \
  "명세 변경이 p99 지연에 미칠 영향을 검토해줘"
```

Pi는 각 `@file` 인자를 `<file name="..."><내용></file>` 블록으로 감싸 첫 사용자 프롬프트 앞부분에 자동 주입합니다.

> **실측 엣지 케이스 — `@file`과 `/템플릿`을 첫 프롬프트에 동시에 섞으면 템플릿이 확장되지 않습니다! ([PI-19](../../../examples/pi/19-prompt-templates-and-at-files/) 6번 검증)**
> Pi는 `@file`을 처리하면서 메시지 맨 앞에 `<file name="...">...</file>` 블록을 붙입니다. 그 결과 메시지 첫 문자가 `/`가 아니게 되므로, 뒤따라오는 `/release-check` 같은 슬래시 템플릿이 확장되지 않고 리터럴 문자열 그대로 LLM에 전달됩니다.
> - **해결 방법**: ① `/템플릿` 호출 시에는 파일 경로를 템플릿 인자(`$1`)로 넘겨 모델이 `read`로 읽게 하거나, ② `@file` 첨부가 꼭 필요하면 일반 자연어 프롬프트와 함께 사용하세요.

---

## 확장 커스텀 CLI 플래그 (`pi.registerFlag`)와 Boolean 파싱 함정 (`PI-19` · `PI-28`)

Extension은 `pi.registerFlag(name, { description, type, default })`로 팀 전용 CLI 옵션을 등록할 수 있습니다. 등록된 플래그는 `pi --approve --help` 출력에도 자동으로 표시됩니다.

```ts
// .pi/extensions/custom-flags.ts (PI-19 실증)
export default function (pi: ExtensionAPI) {
  pi.registerFlag("profile", { description: "실행 프로파일 (standard|release|incident)", type: "string", default: "standard" });
  pi.registerFlag("strict-audit", { description: "엄격 감사 모드", type: "boolean", default: false });

  // ❌ 함정 1: 팩토리 본문 시점에는 아직 2차 CLI 파싱 전이므로 항상 default("standard")만 반환!
  const factoryVal = pi.getFlag("profile");

  // ✅ 정답: session_start 또는 before_agent_start 이후 핸들러에서 조회!
  pi.on("before_agent_start", async (event) => {
    const profile = String(pi.getFlag("profile") ?? "standard");
    const strict = Boolean(pi.getFlag("strict-audit"));
    return { systemPrompt: `${event.systemPrompt}\n[FLAGS] profile=${profile} strict=${strict}` };
  });
}
```

### `registerFlag` 2대 실측 함정 (`PI-19` · `PI-28` · `PI-34`)

1. **팩토리 본문에서 `pi.getFlag()` 호출 금지**: 확장 팩토리 함수가 실행되는 시점은 플래그를 *등록*하는 단계이지 CLI 값을 바인딩한 뒤가 아닙니다. `getFlag()`는 항상 `session_start`, `before_agent_start`, `tool_call` 등 이벤트 핸들러 안에서 읽어야 합니다.
2. **Boolean 커스텀 플래그 바로 뒤에 프롬프트를 놓지 마세요! (`--` 또는 `=true` 필수)**:
   Pi는 확장을 로드하기 **전에** 1차 CLI 인자 파싱을 수행하므로, 확장이 등록한 `--strict-audit`이 `boolean`인지 `string`인지 미리 알 수 없습니다.

   ```bash
   # ❌ 위험: "프롬프트"를 --strict-audit의 값으로 소비해 버려 프롬프트가 비고 LLM 요청 0건으로 종료!
   pi --approve --strict-audit "이 변경을 감사해줘"

   # ✅ 안전 1: -- 구분자 사용 (가장 권장)
   pi --approve --strict-audit -- "이 변경을 감사해줘"

   # ✅ 안전 2: =true 명시
   pi --approve --strict-audit=true "이 변경을 감사해줘"

   # ✅ 안전 3: 뒤에 다른 옵션을 배치
   pi --approve --strict-audit --profile release "이 변경을 감사해줘"
   ```

---

## 스킬 (Skills) — Agent Skills 표준과 점진적 공개 (`PI-04` · `PI-18`)

프롬프트 템플릿이 "단발 호출용 짧은 양식"이라면, **스킬(Skill)**은 모델이 업무 맥락을 보고 필요할 때 스스로 열어 보거나 사용자가 `/skill:<이름>`으로 호출하는 **절차·기준표·양식·스크립트 패키지**입니다.

### 1. 스킬 탐색 경로와 공용 `.agents/skills/`

Pi는 다음 경로의 `<skill-name>/SKILL.md`를 자동 탐지합니다([PI-04](../../../examples/pi/04-skills-and-manual/)).

- 전역: `~/.pi/agent/skills/<name>/SKILL.md`, `~/.agents/skills/<name>/SKILL.md`
- 프로젝트(신뢰 승인 시): `.pi/skills/<name>/SKILL.md`, **`.agents/skills/<name>/SKILL.md`**
- CLI 명시 로드: `--skill <path>` (복수 지정 가능, `--no-skills`와 함께 쓰면 지정 경로만 격리 로드)

> **크로스 하네스 표준화 팁**: 팀 공용 스킬을 **`.agents/skills/`**에 두면 Pi, OpenCode v2, Oh My Pi 세 하네스가 동일한 `SKILL.md` 패키지를 중복 없이 공유할 수 있습니다.

### 2. Pi의 점진적 공개(Progressive Disclosure) 메커니즘

OpenCode v2는 별도의 `skill({ id })` 내장 도구를 통해 스킬을 로드하지만, Minimal Core를 따르는 **Pi는 전용 `skill` 도구를 두지 않습니다.**

```text
  [1단계: 시작 시 시스템 프롬프트 광고]  (매우 가벼움 — 메타데이터만!)
    <available_skills>
      - code-review: 코드 변경의 보안·정합성·유지보수성 리뷰 ... (/path/.pi/skills/code-review/SKILL.md)
      - log-analysis: 대용량 앱 로그의 에러 급증 시간 창과 전조 분석 ... (/path/.pi/skills/log-analysis/SKILL.md)
    </available_skills>
        │
        ▼ (모델이 작업과 일치한다고 판단하거나, 사용자가 /skill:code-review 실행)
  [2단계: 본문 로드]
    · 자동 선택: 모델이 기본 `read` 도구로 해당 SKILL.md 파일을 열람
    · 수동 호출: 사용자가 `/skill:code-review sample_data/orders.py` 입력 시 Pi가 본문을 즉시 주입
        │
        ▼ (SKILL.md 지시에 따라 필요한 것만 추가 열람·실행)
  [3단계: 동봉 자료 온디맨드 활용]
    · references/rubric.md (read)
    · templates/adr.md     (read)
    · scripts/analyze_log.py (bash)
```

이 3단계 구조 덕분에 프로젝트에 스킬이 20개 있어도 초기 `tools` JSON 스키마 증가는 **0바이트**이며([PI-33](../../../examples/pi/33-combined-three-ways-comparison/)), 관련 없는 스킬의 긴 체크리스트나 템플릿은 컨텍스트 창을 전혀 점유하지 않습니다.

### 3. `disable-model-invocation: true` 정식 지원 (`PI-04`)

배포 체크리스트·DB 마이그레이션처럼 **모델이 임의로 자동 실행하면 안 되고 사람이 명시적으로 부를 때만 열어야 하는 스킬**에는 Agent Skills 표준 프론트매터를 선언합니다.

```markdown
---
name: deploy-check
description: 프로덕션 배포 직전 최종 체크리스트 (운영자 수동 호출 전용)
disable-model-invocation: true
---
1. 변경된 마이그레이션 스크립트와 롤백 절차를 확인하세요.
2. 헬스체크 엔드포인트와 알림 채널을 점검하세요.
```

- Pi `1.11.0`은 `disable-model-invocation: true`를 정식 지원해 시스템 프롬프트의 자동 추천 목록(`<available_skills>`)에서 완전히 제외합니다([PI-04](../../../examples/pi/04-skills-and-manual/)).
- 사용자가 **`/skill:deploy-check`**로 직접 호출할 때만 본문이 로드됩니다.
- **형식 오류 스킬의 안전한 건너뛰기 (`PI-18`)**: `description` 필드가 비어 있거나 누락된 잘못된 `SKILL.md`가 있더라도 Pi는 전체 세션을 중단시키지 않고 해당 스킬만 조용히 건너뜁니다.

---

## 실전 도메인 스킬 팩 아키텍처 (`PI-18`)

좋은 스킬은 `SKILL.md` 한 장에 모든 규칙을 500줄씩 몰아넣지 않습니다. [PI-18](../../../examples/pi/18-skill-domain-pack-and-scripts/)이 실증하는 **4종 도메인 스킬 팩 표준 레이아웃**을 따르세요.

```text
.pi/skills/
├── code-review/                  # [유형 A: 참조 기준표 분리]
│   ├── SKILL.md                  # 5대 리뷰 절차 + 읽기 전용 규칙 (짧게 유지)
│   └── references/rubric.md      # 치명/주의/제안 심각도 루브릭 (필요 시 read)
├── adr-writer/                   # [유형 B: 문서 양식 분리]
│   ├── SKILL.md                  # 번호 자동 증가 + 기존 ADR 불변 규칙
│   └── templates/adr.md          # 표준 ADR 4섹션 마크다운 양식
├── log-analysis/                 # [유형 C: 결정적 드릴다운 스크립트]
│   ├── SKILL.md                  # 2단계 드릴다운 절차 (원시 로그 통독 금지)
│   └── scripts/analyze_log.py    # 시간 창별 ERROR 급증·전조 WARN JSON 집계
└── secret-scan/                  # [유형 D: 마스킹 + 종료 코드 계약 스크립트]
    ├── SKILL.md                  # 종료 코드 0/1/2 해석 규칙 + 원문 read 주의
    └── scripts/scan_secrets.py   # 앞 3글자+길이 마스킹(FAK***(29 chars)), exit 0/1/2
```

### 역할 분담의 황금률: 코드 vs LLM

| 담당 | 처리할 일 | 예시 (`PI-18`) |
|---|---|---|
| **번들 Python/Node 스크립트 (`scripts/`)** | 셀 수 있고, 정규식/파서로 100% 결정적 판정이 가능하고, 대용량 입력을 요약해야 하는 일 | `analyze_log.py`(10:40~10:55 ERROR 26건 급증, 직전 10:35~10:40 db WARN 6건 전조 JSON 요약), `scan_secrets.py`(규칙 기반 시크릿 탐지·마스킹) |
| **LLM (`SKILL.md` + `references/`)** | 원인과 맥락의 해석, 수정 우선순위 판단, ADR·리뷰 코멘트 서술 | 장애 근본 원인 가설 도출, `rubric.md` 기반 심각도 판정, 새 ADR 작성 |

### 보안 스크립트 번들 3대 계약 (`PI-18` `secret-scan`)

1. **출력 자동 마스킹**: 탐지된 시크릿 원문을 그대로 stdout에 찍으면 곧바로 LLM 컨텍스트와 세션 JSONL로 유출됩니다. 반드시 `FAK***(29 chars)`처럼 접두어 일부와 길이만 출력하세요.
2. **명확한 종료 코드 계약**: CI와 에이전트가 모두 이해할 수 있도록 종료 코드를 문서화합니다(`0` = 깨끗, `1` = 시크릿 탐지됨 — 에러가 아니라 정상 탐지 결과, `2` = 실행 인자 오류나 읽지 못한 파일 — 결과가 불완전하므로 0건이어도 안전하다는 뜻이 아님). `SKILL.md`에 종료 코드 `1`의 의미를 명시하지 않으면 모델이 스크립트 실패로 오해해 재시도 루프에 빠질 수 있습니다.
3. **마스킹과 직접 `read`의 경계**: 스크립트가 마스킹해 주더라도 모델이 의심 파일을 직접 `read`하면 원문이 노출됩니다. 운영 환경에서는 반드시 전역 확장 가드([PI-07](../../../examples/pi/07-extension-tool-guard/), [PI-12](../../../examples/pi/12-extension-output-redaction/), [PI-17](../../../examples/pi/17-project-trust-boundary-matrix/))와 결합하세요.

### 번들 스크립트 단독 실행과 2단계 드릴다운 흐름 (`PI-18`)

스킬에 포함된 스크립트는 Pi 없이 개발자·CI가 단독으로도 실행할 수 있어야 검증과 디버깅이 쉽습니다.

```bash
# 1) 로그 시간 창 급증 집계 (원시 로그를 통째로 컨텍스트에 넣지 않음!)
python3 examples/pi/18-skill-domain-pack-and-scripts/.pi/skills/log-analysis/scripts/analyze_log.py \
  --json examples/pi/18-skill-domain-pack-and-scripts/sample_data/app.log
# -> 10:40~10:55 ERROR 26건 급증 + 직전 10:35~10:40 db WARN 6건 전조 JSON 출력

# 2) 시크릿 스캔 (발견 시 exit 1 + 마스킹된 JSON 출력, 깨끗하면 exit 0)
python3 examples/pi/18-skill-domain-pack-and-scripts/.pi/skills/secret-scan/scripts/scan_secrets.py \
  --json examples/pi/18-skill-domain-pack-and-scripts/sample_data/src
# -> "preview": "FAK***(29 chars)" 형태로 원문 노출 없이 위치·규칙·길이만 보고
```

> **테스트 픽스처 보안 팁 (`PI-18`)**: 시크릿 스캐너의 테스트 픽스처 파일에 실제 벤더 접두어(`ghp_...`, `AKIA...`, `sk-...`) 완성본을 커밋하면 GitHub push protection에 걸립니다. 저장소 픽스처에는 교육용 접두어(`FAKE_TOK_...`)를 두고, 벤더 패턴 매칭 테스트는 `check.py` 안에서 런타임 문자열 결합으로 임시 샌드박스에 생성해 검증하세요.

---

## 좋은 `description` vs 나쁜 `description` 설계 (`PI-18`)

점진적 공개 단계에서 모델이 보는 정보는 `name`과 `description` 두 줄뿐입니다. 스킬이 잘 선택되지 않는 원인의 90%는 부실한 `description`입니다.

| 구분 | 예시 (`PI-18` `compare-descriptions/`) | 1턴 모델 시야에서의 문제 / 효과 |
|---|---|---|
| **나쁜 `description`** | `"팀 업무에 도움을 줍니다."` | 무엇을 하는지, 언제 켜야 하는지, 도메인 키워드가 전혀 없어 모델이 선택할 근거가 없음 |
| **좋은 `description`** | `"사내 프로젝트 고유 용어('블루문', '에코 게이트웨이', 팀 용어 사전)와 약어의 공식 정의를 조회한다. 사용자가 생소한 팀 용어나 사내 프로젝트명을 언급할 때 사용한다."` | **3요소 충족**: ① 무엇을 하는지 ② 언제 적용하는지 ③ 실제 사용자 발화 키워드(`블루문`, `팀 용어`)를 압축 포함 |

### CI·단일 목적 배치용 스킬 격리 패턴

자동 탐색으로 여러 스킬이 섞이는 것을 원치 않는 CI 작업에서는 `--no-skills` (`-ns`)로 자동 탐색을 끄고 필요한 스킬 폴더 1개만 `--skill`로 정밀 주입합니다([PI-18](../../../examples/pi/18-skill-domain-pack-and-scripts/)).

```bash
pi --approve --no-skills --skill .pi/skills/secret-scan \
  -p "/skill:secret-scan sample_data/src"
```

### 팀 스킬 PR 리뷰 6점 체크리스트

1. **`description` 3요소**: "무엇을 하는가 + 언제 쓰는가 + 사용자가 입력할 실제 용어/키워드"가 2~3문장 안에 들어 있는가?
2. **본문 경량성**: `SKILL.md` 본문이 150줄 이내로 유지되고, 긴 루브릭·양식은 `references/`·`templates/`로 분리되었는가?
3. **동봉 파일 경로 명시**: `SKILL.md` 본문 안에 `references/...`, `templates/...`, `scripts/...`의 정확한 상대 경로와 언제 읽고 실행할지 지시가 있는가?
4. **수동 호출 보호**: 배포·마이그레이션·파괴적 작업 스킬에 `disable-model-invocation: true`가 붙어 있는가?
5. **결정적 스크립트 계약**: `scripts/`가 원문 시크릿을 마스킹하고 종료 코드(`0`/`1`/`2`) 의미를 `SKILL.md`에 명시했는가?
6. **공용 경로 준수**: OpenCode v2·omp와 공유할 팀 스킬은 `.agents/skills/`에 배치했는가?

---

## 프롬프트 템플릿 vs 스킬 vs 확장 선택 체크리스트

- "인자 1~3개만 바꿔 매번 같은 지시를 보낸다" → **Prompt Template** (`.pi/prompts/*.md`)
- "긴 체크리스트, 참고 기준표(`references/`), 템플릿(`templates/`), 결정적 CLI 스크립트(`scripts/`)를 상황에 따라 꺼내 쓴다" → **Skill** (`.pi/skills/` 또는 `.agents/skills/`)
- "`bash` 없는 읽기 전용 에이전트에서 동작해야 하거나, 모델 의지와 무관하게 차단·마스킹·커스텀 CLI 플래그가 필요하다" → **MCP([3장](03-mcp-and-codemode.md)) 또는 Extension([4장](04-extensions-and-packages.md))**

---

## 다음 단계

- [3장: MCP 4종 노출 전략과 QuickJS Codemode 심층](03-mcp-and-codemode.md) — `mcp.json`, Streamable HTTP 재연결, 16도구 52.5% 스키마 절감 실측, 듀얼 MCP 1턴 조인, 장애 격리
