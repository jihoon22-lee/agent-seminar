# V2-22: 플러그인 `ctx.skill.transform` 동적 스킬 주입·필터링 & `skill://` 인트로스펙션

- **난이도**: ★★★ · **모델**: 불필요 (`check.py` 가짜 LLM 검증) · **기준**: opencode v2.6.7

## 목적

정적 `SKILL.md` 파일만으로는 실행 환경(`staging` vs `production`), 배포 상태, 팀 정책에 따라 스킬 목록과 본문을 실시간으로 바꾸기 어렵습니다.
OpenCode v2 플러그인 API는 **`ctx.skill.transform(reg)`**와 **`ctx.skill.list()`**를 제공해, 플러그인이 런타임에 스킬 레지스트리를 직접 조회·추가·수정·제거할 수 있습니다.

이 예제는 다음 네 가지를 실제 `opencode v2.6.7` 바이너리에서 검증합니다.
1. **`reg.add(...)`**: 환경 변수(`DEPLOY_ENV`)에 따라 내용이 달라지는 가상 스킬(`env-runbook`, `skill://env-runbook/SKILL.md`)을 런타임에 동적 생성·주입합니다.
2. **`reg.update(id, mutator)`**: 내장 스킬(`opencode`)의 설명을 제자리(in-place)에서 수정해 팀 정책 문구(`[TEAM-POLICY: V2-ONLY]`)를 덧붙입니다.
3. **`reg.remove(id)` + `policies` (`skill.use: deny`)**: 폐기된 플러그인 스킬(`legacy-deploy-v1`)·내장 스킬(`report`)·파일시스템 스킬(`deprecated-fs-flow`)을 모델 시야와 레지스트리에서 완전히 제거합니다.
4. **`ctx.skill.list()` 인트로스펙션**: 내장 `skill://` 엔트리(`skill://opencode/SKILL.md`, `skill://browser/SKILL.md`), 동적 주입 스킬, 파일시스템 스킬의 최종 합산 상태를 조회합니다.

## v1 대비 변화 & 핵심 개념

| 항목 | OpenCode v1 | OpenCode v2.6.7 (V2-22) |
|---|---|---|
| 런타임 스킬 주입 | 불가 (파일시스템 `SKILL.md`만 지원) | `ctx.skill.transform(reg => reg.add({...}))`로 가상 `skill://` 스킬 동적 주입 |
| 내장 스킬 수정·제거 | 불가 | `reg.update("opencode", ...)` / `reg.remove("report")`로 직접 제어 |
| 스킬 레지스트리 API | 없음 | `reg` 5종 메서드: **`add`, `get`, `list`, `remove`, `update`** |
| 레지스트리 수준 정책 차단 | 없음 (`permission.skill`만 존재) | `policies: [{ action: "skill.use", resource: "...", effect: "deny" }]`로 레지스트리 자체에서 제거 |
| 내장 스킬 경로 표현 | 일반 경로 | 가상 스킴 `skill://<id>/SKILL.md` (`opencode`, `report`, `browser`) |

### 중요 발견: v2.6.7 스킬 변환 파이프라인 실행 순서

실제 `opencode v2.6.7`을 프로빙해 확인한 스킬 로딩 파이프라인 순서는 다음과 같습니다.

```text
[1] 코어 내장 스킬 등록 (skill://opencode, skill://report)
 ↓
[2] 프로젝트 로컬 플러그인 순서대로 ctx.skill.transform 실행
    (01-legacy-catalog.ts → 02-env-skill-transform.ts)
 ↓
[3] 후속 내장 플러그인 등록 (skill://browser + .opencode/skills/* 파일시스템 스킬 로더)
 ↓
[4] policies (action: "skill.use", effect: "deny") 최종 필터링
```

따라서:
- **선행 플러그인 스킬(`legacy-deploy-v1`)과 코어 내장 스킬(`opencode`, `report`)**은 로컬 플러그인의 `ctx.skill.transform` 시점에 `reg.list()`에 이미 들어 있으므로 `reg.update()` / `reg.remove()`로 즉시 제어됩니다.
- **파일시스템 스킬(`.opencode/skills/*`)**은 로컬 플러그인의 `ctx.skill.transform` **이후**에 합류하므로, 파일시스템의 폐기 스킬(`deprecated-fs-flow`)을 레지스트리에서 완전히 숨기려면 `opencode.jsonc`의 **`policies` (`action: "skill.use", effect: "deny"`)**를 함께 사용합니다.

## 파일 구성

```text
22-skill-dynamic-transform/
├── README.md
├── check.py                                          # 9개 항목 자동 검증 (staging/prod 전환 + trace + 차단)
├── opencode.jsonc                                    # policies: deprecated-fs-flow skill.use deny
└── .opencode/
    ├── plugins/
    │   ├── 01-legacy-catalog.ts                      # 구버전 플러그인 스킬(legacy-deploy-v1) 등록 모사
    │   └── 02-env-skill-transform.ts                 # reg.add/update/remove + ctx.skill.list() 스냅샷
    └── skills/
        ├── active-triage/SKILL.md                    # 유지되는 현행 파일시스템 스킬
        └── deprecated-fs-flow/SKILL.md               # policies로 제외되는 폐기 파일시스템 스킬
```

## 실행 방법

### 1. 자동 검증 실행 (`opencode v2.6.7` 실 바이너리 + `FakeLLM`)

```bash
python3 examples/opencode-v2/22-skill-dynamic-transform/check.py
```

### 2. 환경 변수에 따른 동적 스킬 전환 직접 확인

```bash
cd examples/opencode-v2/22-skill-dynamic-transform

# 스테이징 런북 주입 확인
DEPLOY_ENV=staging opencode run --auto "env-runbook 스킬을 열어서 절차를 요약해줘"

# 프로덕션 런북(2인 승인 필수) 주입 확인
DEPLOY_ENV=production opencode run --auto "env-runbook 스킬을 열어서 절차를 요약해줘"
```

## 기대 결과

1. `DEPLOY_ENV=staging`으로 실행하면 `env-runbook`이 `[ENV-RUNBOOK:STAGING]` 본문과 `Base directory for this skill: skill://env-runbook`으로 로드됩니다.
2. `DEPLOY_ENV=production`으로 바꾸면 코드 수정 없이 `[ENV-RUNBOOK:PRODUCTION]`과 `2인 승인 필수` 절차로 즉시 전환됩니다.
3. 내장 `opencode` 스킬 설명 끝에 `[TEAM-POLICY: V2-ONLY]`가 붙습니다.
4. `reg.remove()`로 제거된 `legacy-deploy-v1`, `report`와 `policies`로 차단된 `deprecated-fs-flow`는 `<available_skills>`와 `ctx.skill.list()` 양쪽에서 사라지며, 모델이 ID를 직접 불러도 `Unable to load skill <id>` 오류를 반환합니다.
5. `active-triage`와 내장 `skill://opencode`, `skill://browser`는 정상 유지됩니다.

## 실전 함정 및 주의사항

- **`Skill.Info` 필수 필드**: `reg.add(...)`에 넘기는 객체는 OpenCode v2 스키마(`Skill.Info`)에 따라 `id`, `name`, `path`, `content` 4개 필드가 필수입니다. `path`는 가상 스킬의 경우 `skill://<id>/SKILL.md` 형식을 사용하면 내장 스킬과 일관됩니다.
- **`ctx.skill.list()` 호출 시점**: 플러그인 `setup(ctx)` 안에서 바로 `await ctx.skill.list()`를 호출하면 아직 후속 플러그인과 파일시스템 스킬이 로드되기 전이라 코어 내장 스킬만 보입니다. 전체 최종 인벤토리를 읽으려면 도구 훅(`execute.before`)이나 세션 시작 이후 시점에 호출하세요.
- **로컬 플러그인 파일명 순서**: `.opencode/plugins/`의 파일은 이름 순으로 로드됩니다. 한 플러그인이 등록한 스킬을 다른 플러그인이 `reg.remove()`/`reg.update()`로 후처리하려면 `01-...`, `02-...`처럼 접두 숫자로 순서를 명시하는 편이 안전합니다.
- **`permissions` `deny` vs `policies` `skill.use: deny`**: `permissions`의 `deny`는 에이전트별 권한 평가 단계에서 막으므로 `ctx.skill.list()`에는 스킬이 남아 있습니다(`V2-21`). 반면 `policies`의 `skill.use: deny`는 스킬 레지스트리 자체에서 제외하므로 `ctx.skill.list()`와 `skill({id})` 모두에서 사라집니다.
