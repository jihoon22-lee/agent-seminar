# OMP-30: `task` 병렬 서브에이전트 위임, 커스텀 에이전트 정의 및 모델 오버라이드

- **난이도**: ★★★ · **모델**: 불필요(`RoutingFakeLLM` 자동 검증) · **기준**: `omp/19.8.11`

## 목적

Oh-My-Pi(`omp 19.8.11`)의 내장 `task` 도구를 사용해 **실제 병렬 서브에이전트 실행 파이프라인**을 구성하고 검증합니다.
정적 추출(`omp agents unpack`)에만 그치지 않고, 스레드 안전한 `RoutingFakeLLM`으로 부모 에이전트와 두 병렬 서브에이전트(`scout`, 커스텀 `compliance-auditor`)가 실제로 서로 다른 모델·시스템 프롬프트·도구 표면으로 동시 실행된 뒤 `async.printWake` 자동 전달을 통해 부모에게 합산되는 전 과정을 증명합니다.

## 핵심 구성 요소

1. **번들 서브에이전트 5종 추출 (`omp agents unpack`)**:
   - `reviewer`, `scout`, `security-reviewer`, `sonic`, `task` 5종을 `--dir <경로> --json`으로 추출해 기본 프론트매터 구조를 확인합니다.
2. **커스텀 읽기 전용 에이전트 (`.omp/agents/compliance-auditor.md`)**:
   - `tools: [read, grep]`만 허용해 `write`·`edit`·`bash`·`glob`·`task` 접근을 원천 차단하고, 전용 시스템 프롬프트(`[COMPLIANCE-AUDITOR-SYS]`)를 주입합니다.
3. **프로젝트 서브에이전트 거버넌스 (`.omp/config.yml`)**:
   - `task.disabledAgents: [sonic]`: 불필요한 저추론 에이전트를 위임 목록에서 제거합니다.
   - `task.maxConcurrency: 4`: 동시 실행 서브에이전트 상한을 4개로 제한합니다.
   - `task.agentModelOverrides`: `scout` → `fake/fast-scout`, `compliance-auditor` → `fake/audit-model`로 에이전트별 실행 모델을 분기합니다.
4. **배치 `task` 스키마 + `wake: "all"` 자동 합산**:
   - `omp 19.8.11`의 기본 배치 `task` 도구는 `{ context, tasks: [{ name, agent, task, solutionSpace }], wake }` 형식을 받습니다.
   - 호출 즉시 잡 ID(`ScoutService`, `AuditPolicy`)를 반환하고 백그라운드에서 병렬 실행되며, `async.printWake: true`(기본값) 덕분에 부모가 별도 폴링 없이도 두 작업이 완료되면 `<system-notice>`로 두 `<task-result>` 블록을 한 번에 전달받아 최종 보고서를 작성합니다.

## 실행 흐름

```text
Parent (fake/echo, tools: 11개 전체)
  │
  ├─ Turn 1: task({ context, wake: "all", tasks: [ScoutService(scout), AuditPolicy(compliance-auditor)] })
  │    └─ 즉시 잡 ID 반환 (non-blocking)
  ├─ Turn 2: 부모 중간 응답 ("Dispatched ... awaiting auto-delivered results.")
  │
  ├── [병렬 실행 1] scout (fake/fast-scout)
  │     tools: [glob, grep, read, report_issue, web_search]  (쓰기·bash·task 없음)
  │     └─ read("sample_app/service.py") -> "SCOUT-REPORT: calculate_invoice ..."
  │
  ├── [병렬 실행 2] compliance-auditor (fake/audit-model)
  │     tools: [grep, read, report_issue]                    (glob·web_search도 없음)
  │     systemPrompt: [COMPLIANCE-AUDITOR-SYS] 주입
  │     └─ read("sample_app/policy.yml") -> "COMPLIANCE-VERDICT: policy_version=2026.1 ..."
  │
  └─ Turn 3 (async.printWake 자동 깨움):
        <system-notice> 안에 ScoutService + AuditPolicy 두 <task-result> 동시 전달
        -> 부모 최종 합산 응답 ("AGGREGATED-PARENT-SUMMARY")
```

## 파일 구성

```text
30-subagents-task-parallel-and-custom/
├── README.md
├── check.py                            # 10 checks (unpack, config, render-system, 병렬 실실행)
├── .omp/
│   ├── config.yml                      # disabledAgents, maxConcurrency, agentModelOverrides
│   └── agents/
│       └── compliance-auditor.md       # read/grep 전용 커스텀 서브에이전트
└── sample_app/
    ├── service.py                      # scout 검사 대상
    └── policy.yml                      # compliance-auditor 검사 대상
```

## 실행 방법

```bash
cd examples/omp/30-subagents-task-parallel-and-custom
python3 check.py
```

## `omp 19.8.11` 실전 포인트

1. **배치 `task` 도구 필수 필드**:
   `tasks[]` 각 항목에는 `task`와 `solutionSpace`가 필수이며, `agent`는 최상위가 아니라 각 `tasks[]` 항목 내부에 지정합니다.
2. **서브에이전트 모델 오버라이드 적용 조건**:
   `task.agentModelOverrides`에 지정한 모델이 `models.yml`(또는 인증된 프로바이더)에 존재하면 해당 모델이 즉시 사용되며, 사용 불가할 때만 부모 모델로 폴백합니다.
3. **인쇄 모드(`-p`)에서의 자동 결과 전달**:
   `async.printWake`(기본 `true`)가 활성화되어 있으면 백그라운드 서브에이전트가 종료될 때까지 프로세스가 유지되며, 완료 시 `<system-notice>`로 부모를 자동 재개(wake)합니다. 명시적으로 완료를 대기해야 할 때는 `wait` 도구 또는 `--wait-async` 플래그를 사용할 수 있습니다.
