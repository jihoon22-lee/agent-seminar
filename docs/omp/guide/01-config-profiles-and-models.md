# 1. 설정 계층, 프로필, 모델 역할과 비용 상한

이 문서는 **omp 19.8.11**의 `config.yml`이 어떤 순서로 합쳐지는지, 작업 환경을 프로필로 나누는 방법, 작업 성격에 따라 모델을 나눠 쓰는 방법, 그리고 비용에 상한을 두는 방법을 다룹니다.
"직접 검증"이라고 적은 동작은 예제의 `check.py`가 확인한 것이고, 나머지는 내장 공식 문서(`omp://…`)를 출처로 밝혔습니다.

관련 예제: [OMP-01 설정과 프로필 기본](../../../examples/omp/01-config-and-profiles/) · [OMP-13 시스템 프롬프트 템플릿](../../../examples/omp/13-custom-system-prompt-template/) · [OMP-15 오버레이와 추가 작업 폴더](../../../examples/omp/15-config-overlays-and-workspaces/) · [OMP-16 모델 역할, 프리셋, 비용 가드](../../../examples/omp/16-model-roles-presets-and-cost-guard/)

---

## 설정이 합쳐지는 순서

OMP의 설정 키는 721개입니다. 전부 알 필요는 없고, 같은 키가 여러 곳에 있을 때 누가 이기는지만 알면 됩니다. 아래로 갈수록 우선순위가 높습니다.

| 순위 | 층 | 위치 | 쓰임새 |
|---|---|---|---|
| 1 | 기본값 | 바이너리 내장 | |
| 2 | 전역 | `~/.omp/agent/config.yml` | 개인 취향, 모델 역할, 개인 보안 설정 |
| 3 | 프로젝트 | `<작업 폴더>/.omp/config.yml` | 저장소에 커밋하는 팀 설정 |
| 4 | 오버레이 | `--config <파일>`(여러 번) | CI, 디버깅처럼 이번 실행에만 쓰는 설정 |
| 5 | 환경 변수 | `PI_PY`, `PI_JS` 등 | 셸이나 컨테이너 단위 설정 |
| 6 | 실행 중 덮어쓰기 | `--smol`, `--approval-mode` 등 | 이번 실행의 플래그 |

1~4층은 [OMP-01](../../../examples/omp/01-config-and-profiles/)과 [OMP-15](../../../examples/omp/15-config-overlays-and-workspaces/)가 직접 검증했고, 5~6층은 공식 문서(`omp://settings.md`) 기준입니다. `--config`를 여러 번 주면 뒤에 적은 파일이 이깁니다.

### 실제로 합쳐 보기

OMP-15에는 프로젝트 설정 하나와 오버레이 두 개가 있습니다.

```yaml
# .omp/config.yml (프로젝트)
tui:
  motion: reduced
  titlePrefix: "[proj] "
grep:
  contextAfter: 2
contextFiles:
  extra:
    - AGENTS.local.md
```

```yaml
# overlay-ci.yml (첫 번째 --config)
tui:
  motion: none
  tight: true
grep:
  contextBefore: 3
```

```yaml
# overlay-debug.yml (두 번째 --config)
tui:
  motion: full
  titlePrefix: "[debug] "
```

```bash
omp config list --json --config overlay-ci.yml --config overlay-debug.yml
```

| 키 | 결과 | 값을 정한 층 |
|---|---|---|
| `tui.motion` | `full` | 두 번째 오버레이 |
| `tui.titlePrefix` | `"[debug] "` | 두 번째 오버레이 |
| `tui.tight` | `true` | 첫 번째 오버레이 |
| `grep.contextBefore` | `3` | 첫 번째 오버레이 |
| `grep.contextAfter` | `2` | 프로젝트 |

파일이 통째로 바뀌는 것이 아니라 키 단위로 합쳐집니다. 두 번째 오버레이가 `tui`를 다시 적었어도, 거기에 없는 `tui.tight`는 첫 번째 값이 남습니다.

### 배열은 대부분 교체되고, 세 개만 앞에 덧붙습니다

객체는 키 단위로 합쳐지지만 배열은 다릅니다. 이 차이를 모르면 기본 보호 규칙을 자기도 모르게 지울 수 있습니다.

| 값의 종류 | 합치는 방식 |
|---|---|
| 객체 | 키 단위로 합친다 |
| 숫자, 문자열, 대부분의 배열 | 높은 층의 값으로 통째로 바꾼다 |
| `bash.patterns`, `bashInterceptor.patterns`, `toolInterceptor.rules` | 프로젝트와 오버레이의 항목을 앞에 덧붙인다. 전역 파일에 쓰면 기본값을 대체한다 |
| 이름 있는 `modelPresets` 항목 | 합치지 않고 프리셋 하나를 통째로 바꾼다 |

[OMP-22](../../../examples/omp/22-bash-and-tool-interceptors/)가 세 번째 줄을 `bashInterceptor.patterns`로 직접 검증합니다. 같은 사용자 규칙을 `--config`로 넘기면 기본 규칙인 `grep` 차단이 함께 살아 있고, 전역 `config.yml`에 적으면 기본 규칙이 사라져 `grep`이 통과합니다. 프로젝트 `.omp/config.yml`에 적어도 앞에 덧붙는 것은 격리된 환경에서 따로 확인했습니다. 이 세 배열에 `[]`나 `null`을 적으면 아래층에서 쌓인 목록이 초기화된다는 것은 공식 문서(`omp://settings.md`) 기준입니다. 인터셉터 자체는 [5장](05-security-and-troubleshooting.md)에서 다룹니다.

---

## `omp config`로 읽고 쓰기

```bash
omp config list --scope project --json     # 프로젝트 층이 정한 키만
omp config get tui.motion --config overlay.yml
omp config set grep.contextBefore 5
omp config reset grep.contextBefore        # 전역 파일에서 키를 지워 기본값으로
omp config path                            # 지금 쓰는 에이전트 폴더
```

`--scope`는 `list`에서만 쓸 수 있고 값은 `global`과 `project`입니다. "이 값이 왜 이렇지?"라는 의문이 들면 `list --scope global`과 `list --scope project`를 차례로 비교하면 됩니다. `--json` 출력에는 값과 함께 형식과 설명이 들어 있어서, 문서 대신 검색하기에도 좋습니다.

```bash
omp config list --json | jq 'to_entries[] | select(.key | startswith("ttsr.")) | {key, value: .value.value}'
```

주의할 점은 두 가지입니다.

- **`set`과 `reset`은 항상 전역 파일을 고칩니다.** 프로젝트 파일은 바꾸지 않습니다. 프로젝트에 같은 키가 있으면 `set`을 해도 결과가 달라지지 않습니다. 팀 설정은 `.omp/config.yml`을 직접 편집하세요.
- 배열과 객체는 JSON으로 적습니다. 예: `omp config set contextFiles.extra '["AGENTS.local.md"]'`

프로젝트 설정은 작업 폴더의 `.omp/`에서만 읽습니다. 상위 폴더로 올라가며 찾지 않으므로, 모노레포의 하위 패키지에서 `omp`를 실행하면 루트의 `.omp/config.yml`은 적용되지 않습니다(공식 문서 `omp://settings.md`). `AGENTS.md`는 저장소 루트까지 올라가며 찾기 때문에, 지침은 보이는데 설정만 빠진 상태가 될 수 있습니다. `.omp/rules/`의 규칙도 설정과 마찬가지로 작업 폴더에서만 읽습니다.

---

## 컨텍스트 파일과 추가 작업 폴더

### `contextFiles.extra`

OMP는 `AGENTS.md`와 `CLAUDE.md`를 자동으로 읽습니다. 다른 이름의 파일도 읽히려면 이름을 등록합니다.

```yaml
contextFiles:
  extra:
    - AGENTS.local.md
```

경로가 아니라 파일 이름만 적습니다. 커밋하지 않는 개인 지침을 `AGENTS.local.md`에 두고 `.gitignore`에 넣는 방식이 대표적인 쓰임입니다. 두 파일이 모두 들어갔는지는 `render-system`으로 확인합니다.

```console
$ omp render-system | grep -E "OMP15_(PROJECT|EXTRA)_POLICY"
- OMP15_PROJECT_POLICY: Prefer explicit YAML overlays (`--config`) over mutating shared global settings.
- OMP15_EXTRA_POLICY: Loaded alongside `AGENTS.md` when listed in `contextFiles.extra`.
```

`--no-context-files`를 주면 기본 파일과 추가 파일이 모두 빠집니다. 규칙의 영향을 떼어 놓고 비교할 때 씁니다.

서브에이전트는 이름이 `AGENTS.md`인 파일을 물려받지 않습니다. 서브에이전트까지 지켜야 하는 짧은 규칙은 `.omp/RULES.md`에 둡니다(공식 문서 `omp://context-files.md`).

### `--add-dir`

작업 폴더 밖의 공유 문서나 스키마를 함께 보게 하려면 폴더를 추가합니다.

```bash
omp --add-dir ../shared-schemas --add-dir ../design-docs
```

추가한 폴더는 시스템 프롬프트의 `<workspace-roots>`에 등록됩니다. 세션을 실행할 때만 쓰는 플래그라서 `omp render-system --add-dir`는 `Unknown option` 오류가 납니다. 이 동작은 모두 OMP-15가 직접 검증했습니다.

---

## 환경을 통째로 나누기: 프로필과 `PI_CODING_AGENT_DIR`

업무용과 개인용의 인증, 세션, 설정을 섞지 않으려면 층을 쌓는 대신 폴더를 나눕니다. 방법은 두 가지입니다.

| | `--profile <이름>` / `OMP_PROFILE` | `PI_CODING_AGENT_DIR` |
|---|---|---|
| 바꾸는 위치 | `~/.omp/profiles/<이름>/agent` | 지정한 폴더 |
| 어울리는 곳 | 사람이 계속 쓰는 환경 | CI, 테스트, 일회성 실험 |
| 둘 다 있을 때 | **이긴다** | 무시된다 |

```bash
omp --profile work --alias omp-work        # 업무용 프로필을 여는 셸 명령을 만든다
OMP_PROFILE=experiment omp -p "…"
PI_CODING_AGENT_DIR=/tmp/omp-ci/agent omp -p "…"
```

둘을 함께 쓰면 프로필이 이긴다는 점이 테스트에서 문제를 일으킵니다. `PI_CODING_AGENT_DIR`로 격리했다고 생각했는데 셸에 `OMP_PROFILE`이 남아 있으면 실제 홈 폴더에 기록됩니다. OMP-15는 임시 `HOME`까지 함께 지정해 이 상황을 막습니다. CI에서도 `HOME`을 같이 바꾸는 편이 안전합니다.

---

## 모델 역할과 프리셋

### 역할: 작업마다 다른 모델

세션 하나가 모델 하나만 쓰지는 않습니다. OMP는 작업 성격에 이름을 붙이고, 이름마다 모델을 지정하게 합니다. OMP-16의 검증용 설정은 다음과 같습니다.

```yaml
modelRoles:
  default: fake/main-model
  smol: fake/smol-model
  slow: fake/slow-model
  plan: fake/plan-model
  commit: fake/commit-model
```

| 역할 | 쓰이는 곳 | 이번 실행만 바꾸기 |
|---|---|---|
| `default` | 주 대화 | `--model` |
| `smol` | 가벼운 작업. prewalk의 기본 전환 대상 | `--smol`, `PI_SMOL_MODEL` |
| `slow` | 깊은 분석 | `--slow`, `PI_SLOW_MODEL` |
| `plan` | 플랜 모드 | `--plan`, `PI_PLAN_MODEL` |
| `commit` | 커밋 메시지 | 전용 플래그 없음 |

설정에서 모델을 가리킬 때는 `@smol`, `@slow`처럼 역할 이름을 쓸 수 있습니다. 모델을 바꿀 때 `modelRoles` 한 곳만 고치면 나머지가 따라옵니다.

### 프리셋: 역할 묶음에 이름 붙이기

```yaml
modelPresets:
  fast-ci:
    modelRoles:
      default: fake/smol-model
      smol: fake/smol-model
    defaultThinkingLevel: low
  deep-arch:
    modelRoles:
      default: fake/slow-model
      plan: fake/plan-model
    defaultThinkingLevel: high
```

```bash
omp -p --preset fast-ci "변경된 파일만 빠르게 확인해줘"
```

[OMP-16](../../../examples/omp/16-model-roles-presets-and-cost-guard/)은 `fast-ci`를 고르면 요청의 모델이 `smol-model`, `reasoning_effort`가 `low`가 되는지 요청 본문으로 확인합니다. 틀리기 쉬운 부분은 두 가지입니다.

- 모델은 반드시 `modelRoles:` 아래에 적습니다. 프리셋 바로 아래에 `default:`를 적으면 `Model preset "<name>" is malformed: 'modelRoles' is missing or not a mapping` 오류로 끝납니다.
- 추론 강도의 키는 `defaultThinkingLevel`입니다. `thinking`이나 `thinkingLevel`로 적으면 **오류 없이 무시됩니다.** 프리셋이 듣지 않는다면 이 이름부터 확인하세요.

### 추론 강도와 `thinkingBudgets`

`--thinking`에는 `off`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`, `persistent`, `auto`를 쓸 수 있습니다. 토큰 수로 추론량을 정하는 모델이라면 단계마다 몇 토큰을 쓸지 설정에서 바꿀 수 있습니다.

| 단계 | 기본값 | OMP-16의 프로젝트 설정 |
|---|---|---|
| `minimal` | 1,024 | |
| `low` | 2,048 | 1,500 |
| `medium` | 8,192 | |
| `high` | 16,384 | 12,000 |
| `xhigh`, `max` | 32,768 | |

---

## 비싼 모델로 계획하고 싼 모델로 구현하기

어려운 판단은 대개 앞부분에 몰려 있습니다. 무엇을 어떻게 고칠지 정해지면, 나머지는 가벼운 모델로도 충분할 때가 많습니다. OMP는 이 전환을 두 가지 방식으로 자동화합니다.

| | `--prewalk` | `--plan-yolo` |
|---|---|---|
| 시작 상태 | 평소와 같다 | 읽기 전용 플랜 모드 |
| 전환 시점 | 할 일 목록을 만든 뒤 첫 `write`나 `edit`가 끝났을 때 | 모델이 플랜을 확정했을 때(자동 승인) |
| 전환 대상 | `--prewalk-into`, 기본은 `prewalk.into`의 `@smol` | `--plan-yolo-into`, 기본은 `smol` 역할 |
| 어울리는 일 | 대화하며 진행하는 구현 | 계획을 먼저 고정하고 싶은 무인 실행 |

```bash
omp --prewalk "결제 모듈의 재시도 로직을 정리해줘"
omp -p --plan-yolo --plan-yolo-into @smol "테스트를 새 러너로 옮겨줘"
```

OMP-16에서 `--prewalk`로 세 번 요청이 나갈 때의 모델은 다음과 같았습니다.

```text
요청 1  main-model   todo(init)로 할 일 목록을 만든다
요청 2  main-model   write로 첫 파일을 쓴다
요청 3  smol-model   여기서부터 가벼운 모델이 이어받는다
```

- 기본값은 꺼짐(`prewalk.enabled: false`)입니다. 설정에서 켜 두었어도 `--no-prewalk`로 이번 실행만 끌 수 있고, 이때는 세 요청 모두 `main-model`이었습니다.
- 전환은 한 번만 일어납니다. 할 일 목록이 없으면 전환되지 않습니다.
- `prewalk.auto`를 `suggest`로 두면 작업마다 전환이 어울리는지 판정만 하고 결과를 알려 줍니다. 바로 `on`으로 켜기 전에 판정이 믿을 만한지 볼 수 있습니다. 판정에는 `judge` 역할의 모델이 필요합니다(공식 문서 `omp://prewalk.md`).
- `--plan-yolo`에서 OMP-16이 직접 검증한 것은 플랜 단계에서 작업 폴더에 쓰기가 막힌다는 점까지입니다. 승인 뒤의 모델 전환은 `omp --help`의 설명을 따랐습니다.

---

## 비용과 시간에 상한 두기

무인으로 실행한다면 상한을 꼭 정해 두세요. 설정 파일에 적으면 플래그를 잊어도 적용됩니다.

```yaml
# examples/omp/16-model-roles-presets-and-cost-guard/.omp/config.yml
thinkingBudgets:
  low: 1500
  high: 12000
prewalk:
  into: "@smol"
session:
  warnCost: 0.05
  maxCost: 0.50
```

| 상한 | 플래그 | 넘으면 |
|---|---|---|
| 경고 비용(USD) | `--warn-cost` / `session.warnCost` | 계속 진행하고, JSON 출력에 경고 이벤트를 한 번 남긴다 |
| 최대 비용(USD) | `--max-cost` / `session.maxCost` | 다음 요청을 보내지 않는다. `omp -p`는 **종료 코드 3** |
| 최대 시간 | `--max-time 10m` | 세션을 멈춘다 |

경고 이벤트는 `{"type": "notice", "level": "warning", "source": "cost-gate", …}` 모양입니다. CI에서는 종료 코드 3을 일반 실패와 나눠 처리하면 "코드가 틀렸다"와 "예산이 모자랐다"를 구분할 수 있습니다.

```bash
omp -p --max-cost 0.50 --max-time 10m "변경 내용을 검토해줘"
case $? in
  0) echo "완료" ;;
  3) echo "비용 상한에 도달했습니다" ;;
  *) echo "실패" ;;
esac
```

- 비용에는 서브에이전트가 쓴 금액도 들어갑니다.
- 상한을 넘기 전에 이미 보낸 요청은 끝까지 처리됩니다. 실제 지출은 상한보다 조금 클 수 있습니다.
- 비용은 모델 정의의 단가로 계산합니다. 직접 등록한 모델이라면 `models.yml`에 `cost`를 적었는지 확인하세요. 단가가 없으면 지출이 0으로 잡혀, 상한을 아주 낮게 두어도 경고와 중단이 모두 일어나지 않습니다(격리된 환경에서 실험).

### 쓴 금액 돌아보기: `omp stats`

```bash
omp stats --summary     # 터미널 요약
omp stats --json        # 집계용 JSON
```

`omp stats`는 저장된 세션을 읽어 `~/.omp/stats.db`에 모읍니다. 두 가지 결과가 따라옵니다.

- `--no-session`으로 실행한 작업은 세션이 없으므로 집계되지 않습니다.
- `PI_CODING_AGENT_DIR`를 바꿔도 이 DB의 위치는 `$HOME` 아래 그대로입니다. 테스트에서는 `HOME`도 바꿔야 개인 통계와 섞이지 않습니다.

---

## 시스템 프롬프트를 바꾸는 세 가지 방법

기본 시스템 프롬프트에는 도구 사용법, 작업 방식, 내부 URI 안내가 들어 있어 짧지 않습니다. 단순한 CI 작업이라면 바꾸는 편이 나을 수 있습니다.

| 방법 | 기본 프롬프트 | 어울리는 때 |
|---|---|---|
| `--append-system-prompt`, `APPEND_SYSTEM.md` | 그대로 두고 뒤에 덧붙인다 | 지시 몇 줄만 더할 때 |
| `--system-prompt`, `SYSTEM.md` | 바꾼다. 스킬과 규칙 목록은 남는다 | 역할을 새로 정하되 스킬은 쓰고 싶을 때 |
| `--system-prompt-template`, `SYSTEM_TEMPLATE.md` | 템플릿으로 바꾼다. 넣을 항목을 직접 고른다 | 크기를 줄이거나 구성을 완전히 다루고 싶을 때 |

뒤의 두 플래그는 함께 쓸 수 없습니다. 표의 구분은 공식 문서(`omp://system-prompt-customization.md`) 기준입니다.

[OMP-13](../../../examples/omp/13-custom-system-prompt-template/)의 템플릿은 세 줄입니다.

```text
You are a minimal CI code-audit agent.
[CUSTOM-TEMPLATE-MARKER]
Keep every answer under 5 bullet points and cite file:line.
```

```bash
omp render-system -p > /tmp/default.txt
omp render-system -p --system-prompt-template minimal-prompt.md > /tmp/minimal.txt
omp toks /tmp/default.txt
omp toks /tmp/minimal.txt      # 인자를 두 개 주면 파일로 읽지 않으니 따로 센다
```

이 폴더에서 빈 에이전트 폴더로 재면 14,710바이트가 3,534바이트로 줄었습니다. `o200k_base` 기준으로는 3,528토큰에서 846토큰입니다. 세 줄만 남지 않는 이유는 작업 환경 정보와 일부 도구 안내를 OMP가 템플릿 밖에서 따로 붙이기 때문입니다. OMP-13은 크기가 절반 이하인지, `--append-system-prompt`와 함께 써도 둘 다 모델에게 전달되는지를 직접 검증합니다.

줄어든 만큼 잃는 것도 있습니다. 기본 프롬프트에 있던 도구 사용 지침과 `bash` 명령으로 붙은 도구의 목록이 함께 사라집니다. MCP나 `ast_edit`를 쓰는 작업에는 템플릿보다 덧붙이기가 안전합니다.

---

## advisor: 두 번째 모델이 옆에서 검토하기

advisor는 주 모델의 진행 내용을 따로 읽고 짧은 조언을 끼워 넣는 두 번째 모델입니다. 기본으로 꺼져 있습니다. 이 절은 예제로 검증하지 않았고 공식 문서(`omp://advisor-watchdog.md`)를 요약한 것입니다.

```yaml
modelRoles:
  advisor: anthropic/claude-sonnet-4-5:medium
advisor:
  enabled: true
```

| 조언의 등급 | 전달 방식 |
|---|---|
| `nit`(기본) | 다음 턴 경계에서 조용히 전달한다 |
| `concern` | 끼어들어 방향을 바꾸게 한다. 한 번 끼어든 뒤 `advisor.immuneTurns`(기본 3)턴 동안은 조용히 전달한다 |
| `blocker` | 바로 끼어든다. 쉬는 턴 제한을 받지 않는다 |

- 이번 실행에만 켜려면 `omp -p --advisor "…"`를 씁니다.
- 기본으로 `read`, `grep`, `glob`만 쓸 수 있고, 주 모델의 행동을 승인하거나 막지는 않습니다. 위험한 명령을 막는 용도라면 [5장](05-security-and-troubleshooting.md)의 승인과 인터셉터를 쓰세요.
- 매 턴 검토하면 그만큼 비용이 더 듭니다. `advisor.reviewMode: agent-end`로 두면 마지막 결과만 검토합니다.

---

## 자주 겪는 문제

| 증상 | 원인 | 해결 |
|---|---|---|
| `omp config set`을 했는데 값이 그대로 | 프로젝트 층에 같은 키가 있다 | `list --scope project`로 확인하고 그 파일을 고친다 |
| 하위 폴더에서 실행하니 팀 설정이 빠짐 | 프로젝트 설정은 작업 폴더의 `.omp/`만 읽는다 | 루트에서 실행하거나 `--config`로 넘긴다 |
| 인터셉터에 규칙을 더했더니 기본 규칙이 사라짐 | 전역 파일에 배열을 적어 기본값을 대체했다 | 프로젝트나 `--config`로 옮긴다 |
| 프리셋의 추론 강도가 듣지 않음 | 키 이름이 `defaultThinkingLevel`이 아니다 | 이름을 고친다 |
| CI가 종료 코드 3으로 끝남 | `session.maxCost`에 도달했다 | 상한과 모델 단가를 함께 본다 |
| 테스트가 개인 프로필에 기록함 | `OMP_PROFILE`이 `PI_CODING_AGENT_DIR`를 이겼다 | 변수를 지우고 `HOME`도 격리한다 |

---

## 직접 해 보기

```bash
cd examples/omp/15-config-overlays-and-workspaces
omp config get tui.motion                                   # reduced (프로젝트)
omp config get tui.motion --config overlay-ci.yml           # none
omp config get tui.motion --config overlay-ci.yml --config overlay-debug.yml   # full
python3 check.py

cd ../16-model-roles-presets-and-cost-guard && python3 check.py   # 가짜 모델로 전환과 상한 확인
```

그다음 여러분의 저장소에 `.omp/config.yml`을 만들어 보세요. 처음에는 `session.warnCost`와 `session.maxCost` 두 줄이면 충분합니다.

---

## 다음 단계

- [2장: Rules와 TTSR](02-rules-and-ttsr.md) — 설정으로 표현하기 어려운 팀 규칙을 출력 도중에 적용하기
- [3장: Skills와 MCP](03-skills-and-mcp.md) — 지식과 외부 도구 연결하기
- [5장: 보안과 문제 해결](05-security-and-troubleshooting.md) — 승인 모드와 인터셉터 설정
