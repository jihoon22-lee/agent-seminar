# OMP-25: 커스텀 도구(`pi.typebox` · `pi.zod`), 슬래시 명령, CLI 플래그, 실시간 도구 전환 & 세션 브랜치 복원

- **난이도**: ★★★ · **모델**: 불필요 (`FakeLLM` 자동 검증) · **기준**: `omp/19.8.11`

## 목적

`omp` 확장이 외부 `node_modules` 설치 없이도 완전한 커스텀 워크플로를 구현할 수 있도록 제공하는 핵심 `ExtensionAPI` 5종을 하나의 실전 시나리오(**읽기 전용 리서치 단계 → 쓰기 허용 구현 단계 게이트**)로 묶어 검증합니다.

1. **내장 스키마 라이브러리 (`pi.typebox` + `pi.zod`)**:
   - `omp` 바이너리가 TypeBox(`pi.typebox.Type`)와 Zod(`pi.zod.z`)를 런타임에 내장하고 있어 `package.json`이나 `npm install` 없이도 엄격한 JSON Schema 기반 커스텀 도구(`spec_inspect`, `phase_transition`)를 바로 등록할 수 있습니다.
2. **CLI 플래그 (`pi.registerFlag` / `pi.getFlag`) & 슬래시 명령 (`pi.registerCommand` / `pi.getCommands`)**:
   - `--workflow-phase research|implement`로 초기 단계를 지정하고, `/phase research` 슬래시 명령은 `-p` 비대화형 모드에서도 **LLM 호출 0회**로 즉시 실행됩니다.
3. **세션 도중 도구 표면 실시간 전환 (`pi.setActiveTools` / `pi.getActiveTools` / `pi.getAllTools`)**:
   - `research` 단계에서는 `read`, `grep`, `glob`, `spec_inspect`, `phase_transition`만 모델에 노출하고, `phase_transition(phase="implement")`가 호출되는 순간 `write`, `edit`, `bash`를 활성화합니다.
   - `FakeLLM`이 실제로 수신한 `tools` 배열이 같은 실행 안의 REQ 0/1 → REQ 2 사이에서 바뀌는 것을 직접 검증합니다.
4. **세션 브랜치 상태 영속화 (`pi.appendEntry` + `ctx.sessionManager.getBranch()`)**:
   - 단계 전환 이력을 `customType: "workflow-phase"`로 세션 JSONL에 기록해 두고, `--continue` 또는 `--session <jsonl>`로 재개할 때 `session_start`에서 최신 단계와 활성 도구 세트를 자동 복원합니다.

## 흐름도

```text
[Run 1: --workflow-phase research]
  session_start ─► setActiveTools(RESEARCH)   ──► REQ 0/1 tools: write/edit/bash 없음
  tool: phase_transition("implement")
    ├─ pi.appendEntry("workflow-phase", { phase: "implement", ticket: "OMP-25" })
    └─ pi.setActiveTools(IMPLEMENT)           ──► REQ 2 tools: write/edit/bash 활성화!

[Run 2: --continue]
  session_start ─► ctx.sessionManager.getBranch() ─► "implement" 복원 ─► REQ 0부터 write/edit 활성

[Run 3: --session <file> "/phase research"]
  registerCommand("phase") ─► LLM 0회 호출, appendEntry("research") 기록
  다음 --session <file> 재개 ─► "research" 복원 ─► write/edit 다시 잠금
```

## 파일 구성

```text
25-extension-custom-tool-and-schemas/
├── README.md
├── check.py                                # 12개 시나리오 자동 검증
├── fixtures/
│   └── architecture.md                     # 리서치 단계 참고 문서
└── .omp/
    └── extensions/
        └── phase-workflow.ts               # pi.typebox/pi.zod 도구 + 명령 + 플래그 + 상태 복원
```

## 실행 방법

```bash
cd examples/omp/25-extension-custom-tool-and-schemas
python3 check.py
```

수동 실행 예시:

```bash
# 1) 리서치 단계로 시작
omp --workflow-phase research "fixtures/architecture.md를 읽고 구현 계획을 세워줘"

# 2) 슬래시 명령으로 모델 호출 없이 단계 전환
omp -p --continue "/phase implement"
```

## `omp/19.8.11` 실전 주의사항

1. **스키마 라이브러리는 내장**: `pi.typebox`, `pi.zod`를 바로 쓰면 되고 `package.json`이나 `npm install`이 필요 없습니다.
2. **`pi.getFlag()` 호출 시점**: 확장 팩토리 본문이 실행될 때는 CLI 인자 파싱 전이므로 기본값만 반환됩니다. 반드시 `session_start` 등 이벤트 핸들러 안에서 읽으세요.
3. **내부 시스템 도구(`report_issue`)**: `omp/19.8.11`은 `setActiveTools()`로 목록을 좁혀도 내부 진단 도구(`report_issue`)를 함께 유지할 수 있으므로, 테스트에서는 전체 배열 동등 비교보다 핵심 도구 포함/제외 여부로 검증하는 편이 안전합니다.
