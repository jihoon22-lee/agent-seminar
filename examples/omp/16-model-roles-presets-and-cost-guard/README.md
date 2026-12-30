# OMP-16: 모델 역할 라우팅(`modelRoles`), 프리셋(`modelPresets`), Prewalk/Plan-Yolo & 비용 가드

- **난이도**: ★★☆ · **모델**: 불필요 (`FakeLLM` + CLI) · **기준**: `omp/19.8.11`

## 목적

대규모 작업에서 품질과 비용을 동시에 제어하기 위한 OMP의 모델 라우팅·예산·계측 도구를 검증합니다.

1. **역할 기반 모델 라우팅**: `modelRoles`(`default`, `smol`, `slow`, `plan`, `commit`) 및 CLI 오버라이드(`--smol`, `--slow`, `--plan`)
2. **모델 프리셋 & 추론 예산**: `modelPresets` (`modelRoles` + `defaultThinkingLevel`) + `--preset`, `thinkingBudgets` + `--thinking`
3. **2단계 비용 절감 실행**:
   - `--prewalk` / `--prewalk-into` / `--no-prewalk`: 강한 모델로 `todo(init)` 계획을 세우고 첫 `write`/`edit` 이후 자동으로 `smol` 모델로 핸드오프
   - `--plan-yolo` / `--plan-yolo-into`: 시작 시 작업 트리를 읽기 전용 플랜 모드로 잠그고, 승인 후 대상 모델로 전환
4. **비용·시간 안전장치**: `session.warnCost`, `session.maxCost`, `--warn-cost`(경고 이벤트 발행), `--max-cost`(예산 도달 시 요청 중단 + **exit code 3**), `--max-time`
5. **오프라인 토큰·비용 계측**: `omp toks --json`(OpenAI·Claude·Qwen 등 내장 토크나이저 일괄 측정) 및 `omp stats --summary` / `--json`

## 파일 구성

```text
16-model-roles-presets-and-cost-guard/
├── .omp/
│   └── config.yml        # thinkingBudgets, prewalk.into, session.warnCost/maxCost 프로젝트 기본값
├── sample-prompt.md      # 다국어(한국어+영문+Python) 토크나이저 비교 샘플
├── check.py              # 12개 격리 자동 검증 스크립트
└── README.md             # 이 문서
```

## 검증 명령

```bash
cd examples/omp/16-model-roles-presets-and-cost-guard

# 1) 프로젝트 설정의 thinkingBudgets / session cost guard 확인
omp config list --json --scope=project

# 2) 오프라인 다중 토크나이저 계측 (OpenAI / Claude / Qwen / DeepSeek 등)
omp toks sample-prompt.md
omp toks --json sample-prompt.md

# 3) 누적 사용 통계 확인 (현재 프로필 기준)
omp stats --summary
omp stats --json

# 4) 자동 검증 전체 실행 (호스트 ~/.omp 미변경)
python3 check.py
```

## 핵심 포인트

### 1. `modelPresets` 정확한 YAML 스키마

각 프리셋 아래에는 역할 매핑을 **반드시 `modelRoles:` 키 안에 중첩**하고, 기본 추론 강도는 `defaultThinkingLevel`로 선언합니다.

```yaml
modelPresets:
  fast-ci:
    modelRoles:
      default: fake/smol-model
      smol: fake/smol-model
    defaultThinkingLevel: low
```

`modelRoles` 매핑 없이 `default:`를 바로 적으면 `omp --preset <name>` 실행 시 `Model preset "<name>" is malformed: 'modelRoles' is missing or not a mapping` 오류로 즉시 실패합니다.

### 2. `--prewalk` vs `--plan-yolo`

| 모드 | 시작 상태 | 모델 전환 시점 | 주요 용도 |
|---|---|---|---|
| `--prewalk` | 일반 모드 (`default` 모델) | `todo(op="init")`으로 계획 생성 후 **첫 `write`/`edit` 직후** `--prewalk-into`(기본 `@smol`)로 전환 | 설계·초기 골격만 강한 모델로, 반복 구현은 저비용 모델로 |
| `--plan-yolo` | **읽기 전용 플랜 모드** (작업 트리 `write` 차단, `local://*-plan.md`만 허용) | 첫 플랜 `resolve` 자동 승인 후 `--plan-yolo-into`로 구현 전환 | 비대화형 배치에서 계획 검토 후 자동 구현 |

### 3. 비용 가드 동작 규칙

- **`--warn-cost` / `session.warnCost`**: 누적 비용이 임계치를 넘으면 세션은 계속 진행하되 JSON 스트림에 `{"type": "notice", "level": "warning", "source": "cost-gate", ...}` 이벤트를 1회 발행합니다.
- **`--max-cost` / `session.maxCost`**: 누적 비용이 상한에 도달하면 다음 모델 요청을 보내지 않고 print 모드에서 종료 코드 `3`으로 종료합니다.

## 주의할 점

- **`omp stats`는 저장된 세션(`.jsonl`)을 `$HOME/.omp/stats.db`에 동기화해 집계합니다 (`omp/19.8.11` 실측)**:
  1. `--no-session`으로 실행한 일회성 실행은 통계에 기록되지 않으므로 집계가 필요하면 `--no-session`을 빼야 합니다.
  2. `PI_CODING_AGENT_DIR`만 바꿔도 통계 DB는 여전히 `$HOME/.omp/stats.db`에 저장됩니다. CI나 격리 테스트에서 `omp stats`를 실행할 때는 반드시 임시 `HOME`을 함께 격리해야 호스트 통계 DB를 오염시키지 않습니다.
- **`modelPresets`의 추론 키 이름 (`omp/19.8.11` 실측)**: `thinking`이나 `thinkingLevel`을 적으면 무시되고 기본값(`high`)이 유지됩니다. 반드시 `defaultThinkingLevel`을 사용해야 프리셋의 추론 강도가 요청의 `reasoning_effort`에 반영됩니다.
- **`session.maxCost`는 `config.yml`에 설정되어 있으면 CLI `--max-cost`를 안 줘도 전역/프로젝트 기본 상한으로 작동합니다**: 테스트·실험 시 의도치 않은 exit code `3`을 피하려면 모델 단가(`models.yml`의 `cost`)와 상한값을 함께 확인하세요.
