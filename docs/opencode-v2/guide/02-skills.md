# 2. 스킬: 점진적 공개, 스크립트 번들, 거버넌스와 동적 변환

이 문서는 OpenCode v2(`2.6.7`)에서 스킬이 어떻게 발견되고 점진적으로 로드되는지, `.opencode/skills/`와 `.agents/skills/` 공용화 전략, `references/`·`templates/`·`scripts/`를 묶는 실전 도메인 스킬 설계, 잘 불리는 `description` 작성법, `permissions` vs `disable-model-invocation`의 실제 보안 경계, `ctx.skill.transform`의 파이프라인 순서, 그리고 MCP 서버 제공 스킬까지 총정리합니다.
모든 동작은 **opencode v2.6.7** 바이너리에서 직접 검증했습니다.

관련 예제: [V2-04 스킬 점진적 공개·공용 경로](../../../examples/opencode-v2/04-skills-hotreload/) · [V2-19 코드 리뷰(`references/`)·ADR(`templates/`)](../../../examples/opencode-v2/19-skill-code-review-and-adr/) · [V2-20 로그 분석·시크릿 스캔(`scripts/`)](../../../examples/opencode-v2/20-skill-log-analysis-and-secret-scan/) · [V2-21 `description`·`permissions` 거버넌스](../../../examples/opencode-v2/21-skill-description-and-permissions/) · [V2-22 `ctx.skill.transform`·`skill://`](../../../examples/opencode-v2/22-skill-dynamic-transform/)

---

## 점진적 공개(Progressive Disclosure)와 v2 프로토콜 형식

스킬은 폴더 하나에 `SKILL.md`를 넣어 만드는 **필요할 때 꺼내 보는 업무 매뉴얼 패키지**입니다. `AGENTS.md`처럼 매 턴마다 전문을 컨텍스트에 싣지 않고 3단계로 나눠 읽습니다.

```text
.opencode/skills/<스킬-id>/
├─ SKILL.md            필수. YAML 프론트매터(name, description) + 절차 본문
├─ references/         상세 기준표·루브릭 (본문이 지시할 때만 read)
├─ templates/          산출물 빈 양식 (보고서·ADR 생성 시에만 read)
└─ scripts/            결정적 집계·스캔 코드 (shell로 실행해 작은 JSON만 수신)
```

### 1단계 (항상): `<available_skills>` 카탈로그만 노출

초기 LLM 요청의 시스템 프롬프트에는 모든 스킬의 본문이 빠지고 `<available_skills>` 메타데이터만 들어갑니다. v1과 달리 **`<location>` 경로가 제거되고 `<id>`가 추가**되었습니다([V2-20](../../../examples/opencode-v2/20-skill-log-analysis-and-secret-scan/), [V2-21](../../../examples/opencode-v2/21-skill-description-and-permissions/) 실증).

```xml
<available_skills>
  <skill>
    <id>code-review</id>
    <name>code-review</name>
    <description>팀 코드 리뷰 기준(보안·정합성·에러 처리·가독성)에 따라 코드를 읽기 전용으로 검토한다. "코드 리뷰해줘", "PR 리뷰" 요청에 사용한다.</description>
  </skill>
</available_skills>
```

### 2단계 (필요할 때): `skill({ id })` 호출과 `<skill_content>` + `<skill_files>`

모델이 내장 `skill` 도구를 호출하면(v1의 `skill({ name })` → **v2는 `skill({ id })`**!) 런타임이 다음 네 요소를 도구 결과로 반환합니다([V2-19](../../../examples/opencode-v2/19-skill-code-review-and-adr/) 실증).

1. `<skill_content name="code-review">` 안에 담긴 `SKILL.md` 본문
2. `Base directory for this skill: <스킬 폴더의 절대 경로>` (가상 스킬은 `skill://<id>`)
3. 상대 경로 기준 안내 문구
4. 동봉된 파일 경로 목록 `<skill_files><file>...</file></skill_files>` + **`Note: file list is sampled.`** 안내

> **중요**: `<skill_files>`는 파일이 많은 스킬에서 **표본(sampled)**만 나열합니다. 핵심 참조 문서(`references/severity-rubric.md`)나 템플릿(`templates/adr-template.md`), 스크립트(`scripts/summarize_log.py`)는 반드시 `SKILL.md` 본문 안에 **"언제 어느 파일을 열어라"**라고 명시적으로 적어 두어야 모델이 빠뜨리지 않습니다.

### 3단계 (더 필요할 때): 동봉 파일 열람 또는 스크립트 실행

본문의 지시에 따라 모델이 `read`로 기준표·템플릿을 열거나 `shell`로 번들 스크립트를 실행합니다.

---

## 크로스 하네스 자동 발견, 핫리로드와 내장 `skill://` 스킬

v1에서 만든 `SKILL.md` 스킬은 **한 줄도 고치지 않고 v2에서 그대로 동작**합니다. 탐색 경로와 내장 스킬 체계는 더 넓어졌습니다.

| 탐색 위치 | 범위 | 권장 용도 |
|---|---|---|
| `.opencode/skills/<id>/SKILL.md` | 프로젝트 | OpenCode v2 프로젝트 전용 스킬 |
| **`.agents/skills/<id>/SKILL.md`** | 프로젝트 (공용 표준) | **`opencode v2`, `pi`, `omp` 등 여러 에이전트 하네스를 함께 쓰는 팀의 표준 경로** ([V2-04](../../../examples/opencode-v2/04-skills-hotreload/)) |
| `.claude/skills/<id>/SKILL.md` | 프로젝트 (호환) | Claude Code와 저장소를 공유할 때 자동 탐지 |
| `~/.config/opencode/skills/`, `~/.agents/skills/` | 사용자 전역 | 모든 프로젝트에서 개인이 쓰는 스킬 |
| `skill://<id>/SKILL.md` | 런타임 내장 가상 스킬 | v2.6.7 내장 3종: 코어 **`skill://opencode`**, **`skill://report`**, 후속 내장 **`skill://browser`** ([V2-22](../../../examples/opencode-v2/22-skill-dynamic-transform/)) |

- **실시간 핫리로드**: v2 서버가 스킬 디렉터리를 감시(inotify)하므로 `SKILL.md`를 수정하거나 새 스킬 폴더를 추가해도 세션을 재시작할 필요가 없습니다.
- **`debug skill` 제거 대응**: v1의 `opencode debug skill` 명령은 v2.6.7에서 제거되었습니다. 스킬 로드 여부를 확인할 때는 플러그인의 `await ctx.skill.list()`, HTTP API `GET /api/skill`, 또는 `FakeLLM`으로 실제 모델 요청의 `<available_skills>`를 검사하는 `check.py`([V2-04](../../../examples/opencode-v2/04-skills-hotreload/), [V2-21](../../../examples/opencode-v2/21-skill-description-and-permissions/))를 사용하세요.

---

## 실전 도메인 스킬 팩: `references/`와 `templates/` 분리 (`V2-19`)

실무에서 `SKILL.md` 한 파일에 체크리스트, 200줄짜리 코딩 컨벤션, 문서 양식까지 전부 욱여넣으면 스킬을 열 때마다 컨텍스트가 불필요하게 커집니다. [V2-19](../../../examples/opencode-v2/19-skill-code-review-and-adr/)는 **절차(`SKILL.md`)와 기준표(`references/`)·양식(`templates/`)을 분리하는 2종 스킬 팩**을 보여 줍니다.

1. **`code-review` + `references/severity-rubric.md`**:
   - `SKILL.md`: 5대 검토 영역(보안·정합성·에러 처리·로깅·가독성), 고정 출력 표(`심각도 | 위치 | 문제 | 제안` + `## 요약`), 그리고 **원본 코드를 수정하지 않는 읽기 전용 규칙**만 간결하게 기술합니다.
   - `references/severity-rubric.md`: `치명`/`주의`/`제안` 판정 기준, 머지 게이트 조건, Python 수정 패턴을 별도 파일로 분리해 필요할 때만 `read`합니다.
2. **`adr-writer` + `templates/adr-template.md`**:
   - `SKILL.md`: `docs/adr/`에서 기존 번호를 확인해 다음 번호(`0002`)를 부여하고, 기존 ADR은 수정하지 않으며, 사용자가 말하지 않은 벤치마크나 사실을 지어내지 말라는 규칙을 담습니다.
   - `templates/adr-template.md`: `맥락 → 결정 → 검토한 대안 → 결과` 필수 섹션 양식을 제공합니다.

이 구조 덕분에 1턴 프롬프트에는 두 스킬의 짧은 `description`만 올라가고, 코드 리뷰를 요청할 때는 `adr-writer` 본문이나 템플릿 토큰을 단 1바이트도 소비하지 않습니다.

```text
.opencode/skills/
├─ code-review/
│  ├─ SKILL.md                        5대 검토 영역 + 고정 출력 표 + 읽기 전용 규칙
│  └─ references/severity-rubric.md   치명/주의/제안 등급 기준 + 머지 게이트 + Python 수정 패턴
└─ adr-writer/
   ├─ SKILL.md                        다음 번호 부여 + 기존 ADR 보존 + 사실 지어내지 않기
   └─ templates/adr-template.md       맥락 → 결정 → 검토한 대안 → 결과 빈 양식
```

스킬 로드 시 v2 런타임은 본문 뒤에 아래처럼 동봉 파일 목록을 자동으로 붙여 줍니다.

```xml
Base directory for this skill: /path/to/.opencode/skills/code-review
Relative paths in this skill (e.g., scripts/, references/) are relative to this base directory.
<skill_files>
  <file>/path/to/.opencode/skills/code-review/references/severity-rubric.md</file>
</skill_files>
Note: file list is sampled.
```

---

## 결정적 스크립트 번들 스킬 (`V2-20`)

> **핵심 설계 원칙**: "셀 수 있고 규칙으로 판정할 수 있는 일은 코드(`scripts/`)가, 맥락 해석과 조치 우선순위 판단은 모델이" 담당합니다.

LLM에게 수만 줄짜리 원시 로그를 통째로 읽히면 토큰 비용이 폭증하고 집계 숫자가 흔들립니다. 반대로 `scripts/`에 표준 라이브러리 기반 결정적 스크립트를 동봉하면, 모델은 스크립트를 호출해 **작고 정확한 JSON 요약**만 받아 원인을 해석합니다. [V2-20](../../../examples/opencode-v2/20-skill-log-analysis-and-secret-scan/)은 두 가지 대표 패턴을 검증합니다.

### 1. 2단계 드릴다운 로그 분석 (`log-analysis` + `scripts/summarize_log.py`)

```bash
# 1단계: 전체 로그 5분 창 요약 → 10:40~10:55 ERROR 44건 급증 포착
python3 .opencode/skills/log-analysis/scripts/summarize_log.py sample_data/app.log --window 5m --top 10

# 2단계: 급증 직전 5분(10:35~10:40) db 컴포넌트 1분 창 드릴다운 → 커넥션 풀 포화 전조 포착
python3 .opencode/skills/log-analysis/scripts/summarize_log.py sample_data/app.log \
  --from 2026-11-03T10:35:00 --to 2026-11-03T10:40:00 --component db --window 1m --sample 10
```

### 2. 컨텍스트 유출 없는 시크릿 스캔 (`secret-scan` + `scripts/scan_secrets.py`)

- 정규식 + URL 자격 증명 + 개인 키 헤더 + 섀넌 엔트로피로 스캔하되, 탐지된 값은 **`FAK***(29 chars)`**처럼 앞 3글자와 길이만 출력합니다. 같은 줄에 규칙이 찾지 못한 비밀값이 있을 수 있으므로 원본 줄은 출력하지 않고 키 이름만 붙입니다. 그래서 원문 시크릿이 모델 컨텍스트와 세션 DB에 남지 않습니다.
- **종료 코드 계약 명시**: `scan_secrets.py`는 CI/pre-commit 관례에 따라 탐지 없음 `0`, 시크릿 발견 `1`, 사용 오류나 읽지 못한 파일이 있으면 `2`를 반환합니다. `SKILL.md`에 종료 코드 `1`이 "스크립트 고장이 아니라 시크릿 발견"임을 명시해야 모델이 재시도 루프에 빠지지 않습니다.

```json
// python3 .opencode/skills/secret-scan/scripts/scan_secrets.py --json sample_data/src (exit 1)
{
  "finding_count": 6,
  "findings": [
    {
      "file": "config.py",
      "line": 4,
      "rule": "known-token-prefix",
      "severity": "critical",
      "masked_excerpt": "PAYMENT_TOKEN: FAK***(29 chars)"
    }
  ]
}
```

### 스크립트 스킬 실무 주의사항

- **경로 기준 혼동 금지**: `shell` 도구의 작업 디렉터리(`cwd`)는 프로젝트 루트이고, 스크립트는 `Base directory for this skill` 아래 `scripts/`에 있습니다. 스크립트 실행 경로는 `Base directory` 기준 절대경로로, 분석 대상 파일은 프로젝트 루트 기준 상대경로로 넘기도록 `SKILL.md`에 예시 명령을 적어 두세요.
- **GitHub push protection 주의**: 테스트 픽스처에 실제 벤더 접두어(`ghp_`, `AKIA`, `sk-`)를 완성형으로 커밋하면 원격 푸시가 차단됩니다. 픽스처에는 `FAKE_TOK_` 같은 교육용 접두어를 쓰고, 벤더 패턴 매칭은 테스트 실행 시 문자열 조립으로 검증하세요.
- **`shell` 권한 의존성**: 스크립트 번들 스킬은 결국 모델이 `shell` 도구를 호출해야 실행됩니다. `shell`이 `deny`된 읽기 전용 에이전트에서는 스크립트를 실행할 수 없으므로, 그 경우 MCP 서버나 플러그인 커스텀 도구를 선택해야 합니다([V2-32](../../../examples/opencode-v2/32-combined-three-ways/)).

---

## 잘 불리는 `description` 설계 (`V2-21`)

스킬이 10개, 20개로 늘어나면 모델이 스킬을 열지 말지 결정할 단서는 오직 `<available_skills>`의 `id`, `name`, `description`뿐입니다. [V2-21](../../../examples/opencode-v2/21-skill-description-and-permissions/)의 `variant-bad` vs `variant-good` 대조가 핵심을 보여 줍니다.

| 구분 | `description` 예시 | 결과 |
|---|---|---|
| **Bad (`variant-bad`)** | `팀 업무에 도움을 줍니다.` | 너무 모호해 모델이 스킬 존재 의도를 파악하지 못하고 호출을 건너뜀 |
| **Good (`variant-good`)** | `팀 내부 용어·약어·코드네임(블루문, 팔콘, RFC-lite 등)의 뜻을 담은 사전. 사용자가 "팀 용어", "약어", "~가 뭐야", "무슨 뜻이야"처럼 이 팀에서만 쓰는 말의 의미를 물을 때 사용한다.` | "블루문이 무슨 뜻이야?" 같은 요청에서 높은 정확도로 자동 선택됨 |

### 좋은 `description` 3요소 공식

1. **무엇을 하는가**: 스킬의 핵심 책임과 산출물을 한 문장으로 선언합니다.
2. **언제 쓰는가**: 트리거 조건과 대상 파일/업무 상황을 명시합니다.
3. **실제 사용자 발화·고유 용어**: 팀원이 한국어·영어로 실제로 입력할 질문 표현(`"코드 리뷰해줘"`, `"ADR로 남겨줘"`, `"블루문"`)을 2~4개 넣습니다. 본문에만 적으면 스킬이 열리기 전까지 모델이 볼 수 없습니다.

> 참고: `SKILL.md`에서 `description`을 완전히 생략하면 v2.6.7은 해당 스킬을 `<available_skills>` 목록에서 자동으로 숨깁니다([V2-21](../../../examples/opencode-v2/21-skill-description-and-permissions/) `scratch-notes` 실증).

---

## 스킬 거버넌스: `permissions` 강제 차단 vs `disable-model-invocation` (`V2-21`)

운영 배포(`deploy-prod`)나 정산 감사(`audit-billing`)처럼 민감한 스킬을 통제할 때는 **`permissions`의 `effect: "deny"`**와 프론트매터의 **`disable-model-invocation: true`**를 정확히 구분해야 합니다.

```jsonc
// governance/opencode.jsonc (last-match-wins: 넓은 * 규칙을 먼저, 좁은 예외를 뒤에!)
{
  "permissions": [
    { "action": "skill", "resource": "*", "effect": "allow" },
    { "action": "skill", "resource": "deploy-*", "effect": "deny" },
    { "action": "skill", "resource": "audit-*", "effect": "ask" }
  ]
}
```

### 5가지 제어 방식 완전 비교 (`opencode v2.6.7` 실증)

| 제어 방식 (예제 스킬) | `<available_skills>` 노출 | `--auto`에서 `skill({ id })` | `--auto` 없이 호출 | `ctx.skill.list()` 조회 |
|---|---|---|---|---|
| `effect: "allow"` (`safe-check`) | 보임 | 허용 | 허용 | 보임 |
| `effect: "ask"` (`audit-billing`) | 보임 | 자동 승인 | 자동 거절 (`permission.rejected`) | 보임 |
| **`effect: "deny"` (`deploy-prod`)** | **숨김** | **강제 차단 (`Permission denied: skill`)** | **강제 차단** | 보임 (레지스트리 자체는 유지) |
| **`disable-model-invocation: true` (`nightly-cleanup`)** | **숨김 (`autoinvoke: false`)** | **허용됨 (소프트 숨김!)** | **허용됨** | 보임 (`autoinvoke: false`) |
| `description` 생략 (`scratch-notes`) | **숨김** | 허용됨 | 허용됨 | 보임 |

> **치명적 오해 방지 — `disable-model-invocation: true`는 보안 장치가 아닙니다!**
> v1.19.5에서는 이 키가 완전히 무시되었습니다. v2.6.7에서는 `autoinvoke: false`로 반영되어 `<available_skills>`에서 숨겨 주는 효과가 생겼지만, **모델이 과거 대화나 사용자 프롬프트에서 ID를 알아내 `skill({ id: "nightly-cleanup" })`를 직접 호출하면 그대로 로드됩니다.**
> 진짜 차단이 필요한 위험 스킬은 반드시 **`permissions`의 `effect: "deny"`** 또는 **`policies`의 `action: "skill.use", effect: "deny"`**로 막으세요.

### 에이전트별 권한 오버라이드

기본 `build` 에이전트에는 `deploy-*`를 `deny`해 두고, `.opencode/agents/release.md` 전용 에이전트에서만 `action: skill, resource: "deploy-*", effect: allow`를 선언하면 `--agent release`로 전환한 릴리스 담당 세션에서만 `deploy-prod` 스킬이 목록에 나타나고 정상 로드됩니다([V2-21](../../../examples/opencode-v2/21-skill-description-and-permissions/)).

```markdown
<!-- governance/.opencode/agents/release.md (V2-21) -->
---
name: release
description: 운영 배포 절차(deploy-*) 스킬 사용이 허가된 릴리스 전담 에이전트
mode: primary
permissions:
  - action: skill
    resource: "deploy-*"
    effect: allow
---
운영 배포 전 점검과 롤백 계획을 확인한 뒤 절차를 안내하세요.
```

한편 플러그인에서 `await ctx.skill.list()`를 호출하면 에이전트별 `permissions` 필터링 이전의 전체 레지스트리 메타데이터가 반환되며, `disable-model-invocation: true`가 붙은 스킬은 `autoinvoke: false` 속성으로 구분할 수 있습니다.

```json
[
  { "id": "opencode",        "path": "skill://opencode/SKILL.md", "autoinvoke": true },
  { "id": "deploy-prod",     "path": ".../deploy-prod/SKILL.md",  "autoinvoke": true },
  { "id": "nightly-cleanup", "path": ".../nightly-cleanup/SKILL.md", "autoinvoke": false }
]
```

---

## 플러그인 `ctx.skill.transform(reg)`와 파이프라인 실행 순서 (`V2-22`)

환경(`staging` vs `production`)이나 팀 정책에 따라 스킬 목록과 본문을 런타임에 동적으로 바꾸고 싶을 때는 플러그인의 **`ctx.skill.transform(reg)`**를 사용합니다. `reg` 레지스트리는 **`add`, `get`, `list`, `remove`, `update`** 5가지 메서드를 제공합니다.

```ts
await ctx.skill.transform((reg: any) => {
  const env = process.env.DEPLOY_ENV || "staging";
  // 1) 가상 스킬 동적 주입 (Skill.Info 필수 4필드: id, name, path, content)
  reg.add({
    id: "env-runbook",
    name: "env-runbook",
    path: "skill://env-runbook/SKILL.md",
    description: `${env} 환경 전용 배포 런북`,
    content: env === "production" ? "# [ENV-RUNBOOK:PRODUCTION]\n- 2인 승인 필수" : "# [ENV-RUNBOOK:STAGING]\n- 자동 배포 가능",
  });
  // 2) 코어 내장 스킬 설명 제자리(in-place) 보강
  reg.update("opencode", (s: any) => {
    s.description = `${s.description} [TEAM-POLICY: V2-ONLY]`;
  });
  // 3) 선행 플러그인·코어 내장 스킬 제거
  reg.remove("report");
  reg.remove("legacy-deploy-v1");
});
```

### 중요 실측: v2.6.7 스킬 로딩 파이프라인 4단계 순서 (`V2-22`)

실제 `opencode v2.6.7`을 프로빙해 확인한 실행 순서는 다음과 같습니다.

```text
  [1] 코어 내장 스킬 등록 (skill://opencode, skill://report)
       ↓
  [2] 프로젝트 로컬 플러그인 이름순으로 ctx.skill.transform 실행
      (예: 01-legacy-catalog.ts → 02-env-skill-transform.ts)
       ↓
  [3] 후속 내장 플러그인 등록 (skill://browser + .opencode/skills/* 파일시스템 로더)
       ↓
  [4] opencode.jsonc의 policies (action: "skill.use", effect: "deny") 최종 필터링
```

이 순서 때문에 실무에서 세 가지 규칙을 반드시 기억해야 합니다.

1. **파일시스템 폐기 스킬 제거에는 `policies` 결합**: `.opencode/skills/*` 파일시스템 스킬은 로컬 플러그인의 `ctx.skill.transform` **이후**([3]단계)에 합류합니다. 따라서 로컬 플러그인에서 `reg.remove("deprecated-fs-flow")`를 불러도 그 시점에는 아직 레지스트리에 없습니다. 파일시스템의 폐기 스킬을 레지스트리에서 완전히 지우려면 `opencode.jsonc`에 **`policies: [{ "action": "skill.use", "resource": "deprecated-fs-flow", "effect": "deny" }]`**를 추가하세요([4]단계).
2. **`permissions` `deny` vs `policies` `skill.use: deny`**: `permissions` `deny`는 에이전트 권한 평가 시점에 막아 `ctx.skill.list()`에는 남지만, `policies`의 `skill.use: deny`는 레지스트리 자체에서 제외하므로 `ctx.skill.list()`와 `skill({ id })`(`Unable to load skill <id>`) 양쪽에서 완전히 사라집니다.
3. **`ctx.skill.list()` 호출 시점과 플러그인 정렬**: 플러그인 `setup(ctx)` 안에서 바로 `await ctx.skill.list()`를 호출하면 [3]단계 이전이라 파일시스템 스킬이 아직 안 보입니다. 전체 최종 인벤토리를 조회하려면 도구 훅(`execute.before`)이나 세션 시작 이후에 호출하고, 로컬 플러그인 간 `transform` 순서를 제어할 때는 `01-`, `02-` 파일명 접두 숫자를 쓰세요.

---

## MCP 서버 제공 스킬 (`<server>:<skill>`)

OpenCode v2에서는 원격·로컬 MCP 서버가 자체 업무 절차 스킬을 `<server>:<skill>` 네임스페이스로 함께 배포할 수 있습니다. 팀 공용 배포 서버나 장애 대응 서버가 도구와 함께 최신 런북 스킬까지 한꺼번에 제공하는 패턴에 유리합니다.

외부 서버에서 내려오는 지시문은 프롬프트 인젝션 경로가 될 수 있으므로, v2는 **버전별 사용자 승인 플로우**를 거쳐 승인된 버전의 서버 스킬만 에이전트 컨텍스트에 로드합니다. 서버 측 스킬 본문이 바뀌어 버전이 올라가면 다시 승인을 요구합니다.

---

## 스킬 설계 체크리스트 및 함정 요약

- [ ] `SKILL.md` 프론트매터에 `name`과 3요소(무엇 + 언제 + 한국어/영어 트리거 표현)가 담긴 `description`을 적었는가?
- [ ] 긴 기준표는 `references/`, 산출물 양식은 `templates/`, 집계·스캔 로직은 `scripts/`로 분리하고 `SKILL.md` 본문에 호출 조건을 명시했는가?
- [ ] 멀티 하네스(`opencode v2`, `pi`, `omp`) 공용 스킬은 `.agents/skills/`에 두었는가?
- [ ] 본문이나 프롬프트에 v1 습관(`skill({ name: ... })`, `bash` 도구명)이 남아 있지 않은가? (`id`, `shell` 사용)
- [ ] 위험 스킬 차단을 `disable-model-invocation: true`에 의존하지 않고 `permissions` `deny` 또는 `policies` `skill.use: deny`로 잠갔는가?
- [ ] 스크립트 스킬이 `shell` 차단 에이전트에서 돌아야 한다면 MCP 또는 플러그인 도구로 전환을 검토했는가?

다음 장에서는 OpenCode v2의 가장 큰 생산성·토큰 혁신인 `mcp.servers`, **Code Mode (`execute`)**, Streamable HTTP 원격 재연결, `resources`/`prompts`, 그리고 `ctx.mcp.transform`을 깊이 파고듭니다. → [3. MCP v2와 Code Mode](03-mcp.md)
