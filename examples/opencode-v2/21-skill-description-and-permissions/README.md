# V2-21: 스킬 `description` 설계 & `permissions` 거버넌스 (`allow` / `deny` / `ask` / 에이전트 오버라이드)

- **난이도**: ★★☆ · **모델**: 불필요 (`check.py` 가짜 LLM 검증) · **기준**: opencode v2.6.7

## 목적

스킬이 늘어나면 실무에서 두 가지 문제가 동시에 생깁니다.
1. **안 불리는 스킬**: `SKILL.md` 본문이 아무리 좋아도 `description` 한 줄이 모호하면 모델이 스킬을 열지 않습니다.
2. **너무 자주 불리는 위험 스킬**: 운영 배포(`deploy-prod`)나 정산 감사(`audit-billing`)처럼 모델이 자율적으로 호출하면 안 되는 스킬을 확실히 제어해야 합니다.

이 예제는 OpenCode v2.6.7에서 **`description` 설계 원칙**, **`permissions` 기반 스킬 통제(`allow` / `deny` / `ask`)**, **`disable-model-invocation: true`의 실제 동작과 한계**, **에이전트별 권한 오버라이드(`release`)**, 그리고 **플러그인 `ctx.skill.list()`의 가시성**을 실제 바이너리로 검증합니다.

## v1 대비 변화 & 핵심 개념

| 항목 | OpenCode v1.19.5 (S5a / S5b) | OpenCode v2.6.7 (V2-21) |
|---|---|---|
| 권한 설정 문법 | `"permission": { "skill": { "*": "allow", "deploy-*": "deny" } }` | `"permissions": [ { "action": "skill", "resource": "deploy-*", "effect": "deny" } ]` |
| `disable-model-invocation: true` | **무시됨** (목록에도 나오고 호출도 됨) | **`autoinvoke: false`로 반영** — `<available_skills>` 목록에서는 숨겨지지만, **직접 `skill({id})` 호출은 여전히 성공** (보안 차단이 아님!) |
| `<available_skills>` 필드 | `<name>`, `<description>`, `<location>` | `<id>`, `<name>`, `<description>` (`<location>` 제거) |
| 에이전트 오버라이드 | `.opencode/agents/release.md`의 `permission.skill` | `.opencode/agents/release.md`의 `permissions` 배열 (`action: skill`) |
| `opencode run --command` | `--command <스킬ID>`로 수동 호출 지원 | `--command` 플래그 제거됨 (TUI `/skills` 또는 API `/api/session/{id}/command` 사용) |
| 스킬 인벤토리 조회 | `opencode debug skill` CLI | `debug skill` 제거 → 플러그인 **`ctx.skill.list()`** 또는 HTTP `GET /api/skill` 사용 |

### `permissions` vs `disable-model-invocation` 한눈에 비교

| 제어 방식 | `<available_skills>` 노출 | `--auto`에서 `skill({id})` 호출 | `--auto` 없이 호출 | `ctx.skill.list()` 조회 |
|---|---|---|---|---|
| `effect: "allow"` (`safe-check`) | 보임 | 허용 | 허용 | 보임 |
| `effect: "ask"` (`audit-billing`) | 보임 | 자동 승인 | 자동 거절 (`permission.rejected`) | 보임 |
| `effect: "deny"` (`deploy-prod`) | **숨김** | **차단 (`Permission denied: skill`)** | **차단** | **보임** (발견 목록 자체는 유지) |
| `disable-model-invocation: true` (`nightly-cleanup`) | **숨김** (`autoinvoke: false`) | **허용됨** (소프트 숨김!) | **허용됨** | 보임 (`autoinvoke: false`) |
| `description` 생략 (`scratch-notes`) | **숨김** | 허용됨 | 허용됨 | 보임 |

## 파일 구성

```text
21-skill-description-and-permissions/
├── README.md
├── check.py                                          # 11개 항목 자동 검증
├── variant-bad/.opencode/skills/team-glossary/       # 모호한 description ("팀 업무에 도움을 줍니다.")
│   └── SKILL.md
├── variant-good/.opencode/skills/team-glossary/      # 무엇 + 언제 + 한국어 트리거 문구 + 예시 포함
│   └── SKILL.md
└── governance/
    ├── opencode.jsonc                                # permissions: * allow → deploy-* deny → audit-* ask
    └── .opencode/
        ├── agents/release.md                         # deploy-* 스킬을 허용하는 전용 에이전트
        ├── plugins/skill-inventory.ts                # ctx.skill.list() 가시성 기록 (환경 변수 지정 시)
        └── skills/
            ├── safe-check/SKILL.md                   # 기본 허용 스킬
            ├── deploy-prod/SKILL.md                  # permissions deny 대상
            ├── audit-billing/SKILL.md                # permissions ask 대상
            ├── nightly-cleanup/SKILL.md              # disable-model-invocation: true 비교군
            └── scratch-notes/SKILL.md                # description 생략 비교군
```

## 실행 방법

### 1. 자동 검증 실행 (`opencode v2.6.7` 실 바이너리 + `FakeLLM`)

```bash
python3 examples/opencode-v2/21-skill-description-and-permissions/check.py
```

### 2. 직접 체험해 보기 (대화형 / CLI)

```bash
# 좋은 description 비교 (variant-good vs variant-bad)
cd examples/opencode-v2/21-skill-description-and-permissions/variant-good
opencode run --auto "우리 팀에서 '블루문'이 정확히 무슨 뜻이야?"

# 거버넌스: 기본 build 에이전트는 deploy-prod 차단, release 에이전트는 허용
cd ../governance
opencode run --auto "deploy-prod 스킬로 운영 배포 절차를 확인해줘"
opencode run --agent release --auto "deploy-prod 스킬로 운영 배포 절차를 확인해줘"
```

## 기대 결과

`check.py`는 다음 11개 시나리오를 실제 `opencode v2.6.7` 바이너리에서 결정적으로 검증합니다.

1. `variant-bad`와 `variant-good` 모두 본문(`[TEAM-GLOSSARY-BODY]`)을 초기 요청에 넣지 않으며, `variant-good`만 한국어 트리거 키워드(`블루문`, `팀 용어`)를 `<available_skills>`에 전달합니다.
2. `governance/` 기본 `build` 에이전트(`--auto`)에서는 `safe-check`와 `audit-billing`만 `<available_skills>`에 노출되고 `deploy-prod`, `nightly-cleanup`, `scratch-notes`는 숨겨집니다.
3. `deploy-prod`는 `--auto`를 켜도 `{"error":{"type":"permission.rejected","message":"Permission denied: skill"}}`로 강제 차단됩니다.
4. `nightly-cleanup`(`disable-model-invocation: true`)은 목록에서 숨겨지지만 직접 `skill({id: "nightly-cleanup"})` 호출은 성공합니다.
5. `audit-billing`(`effect: "ask"`)은 `--auto`가 없으면 자동 거절되고, `--auto`가 있으면 로드됩니다.
6. 규칙 순서를 뒤집어 `deploy-* deny` 뒤에 `* allow`를 두면 `last-match-wins` 규칙으로 인해 `deploy-prod`가 다시 열립니다.
7. `--agent release`로 전환하면 에이전트 규칙이 프로젝트 `deny`를 덮어써 `deploy-prod`가 목록에 나타나고 정상 로드됩니다.
8. 플러그인의 `ctx.skill.list()`는 `deny`된 `deploy-prod`를 포함한 모든 스킬과 `nightly-cleanup`의 `autoinvoke: false` 속성을 조회합니다.

## 실전 함정 및 주의사항

- **`disable-model-invocation: true`를 보안 장치로 착각하지 말 것**: v2.6.7에서는 v1과 달리 `<available_skills>`에서 숨겨 주는 효과가 생겼지만(`autoinvoke: false`), 모델이 과거 대화나 사용자 메시지에서 ID를 알아내 `skill({id: ...})`를 직접 부르면 그대로 로드됩니다. 강제 차단이 필요하면 반드시 `permissions`의 `effect: "deny"` 또는 `policies`의 `action: "skill.use", effect: "deny"`를 사용하세요.
- **규칙 순서(`last-match-wins`)**: `permissions` 배열은 위에서 아래로 평가되며 **마지막으로 일치한 규칙이 최종 승리**합니다. 넓은 규칙(`"resource": "*"`)을 항상 앞에 두고, 예외 규칙(`"deploy-*"`)을 뒤에 배치하세요.
- **좋은 `description` 작성 3요소**: ① 무엇을 하는 스킬인지 ② 언제 써야 하는지 ③ 사용자가 실제로 입력할 한국어/영어 트리거 표현과 고유 용어 예시를 한두 문장 안에 압축해 적으세요. 본문에만 적으면 스킬이 열리기 전까지 모델이 볼 수 없습니다.
- **`ctx.skill.list()` vs 모델 시야**: `ctx.skill.list()`는 에이전트별 `permissions` 필터링 이전의 등록된 스킬 목록을 반환합니다. 반면 `policies`의 `skill.use: deny`는 레지스트리 수준에서 스킬 자체를 제외합니다(자세한 내용은 `V2-22` 참고).
