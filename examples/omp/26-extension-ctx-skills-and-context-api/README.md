# OMP-26: OMP 전용 `ctx` API — 스킬 동적 숨김, 컨텍스트 텔레메트리, 내장 도구 위임(`invokeTool`) & 비파괴 프루닝

- **난이도**: ★★★ · **모델**: 불필요 (`FakeLLM` 자동 검증) · **기준**: `omp/19.8.11`

## 목적

Pi와 차별화되는 **`omp/19.8.11` 전용 `ExtensionContext`(`ctx`) API** 5가지를 실제 바이너리로 프로빙·검증하는 심화 예제입니다.

1. **`await ctx.hideSkill(name)` / `await ctx.unhideSkill(name)` & `ctx.skills`**:
   - 프로젝트 스킬(`incident-playbook`)을 런타임에 시스템 프롬프트의 `<skills>` 목록에서 즉시 숨기거나 복원합니다.
   - 숨겨진 스킬이라도 `ctx.skills`에는 그대로 남아 있으며, `read({ path: "skill://incident-playbook" })`로 직접 읽는 것은 계속 허용됩니다.
2. **`await ctx.invokeTool(params)` (내장 도구 오버라이드 전용 위임 API)**:
   - 확장이 내장 도구와 같은 이름(`name: "read"`)으로 도구를 등록할 때만 `ctx.invokeTool`이 활성화됩니다.
   - 별도의 파일 I/O를 재구현하지 않고 `await ctx.invokeTool(params)`로 네이티브 `read`(로컬 파일, `skill://` 내부 URI, 라인 셀렉터 포함)에 위임하면서 감사·주입 로직을 감쌀 수 있습니다.
3. **`ctx.addAdditionalContext(text)`**:
   - 도구 `execute(..., ctx)` 내부에서 호출하면 해당 도구 결과 직후 다음 모델 턴의 컨텍스트 메시지로 추가 정보를 자동 주입합니다.
4. **`ctx.getContextUsage()` / `await ctx.getContextBreakdown()` / `ctx.getSystemPrompt()`**:
   - 현재 토큰 사용량(`tokens`, `contextWindow`, `percent`), 카테고리별 상세 토큰 분해(`systemPrompt`, `systemTools`, `systemContext`, `skills`, `messages`, `freeTokens`, `thresholdTokens`), 시스템 프롬프트 블록 배열(`string[]`)을 실시간 조회합니다.
5. **`pi.on("context", ...)` 비파괴적 컨텍스트 프루닝**:
   - `verbose-dump.log` 같은 대용량 `read` 결과를 LLM 요청 직전에 `[CONTEXT-PRUNED ...]` 한 줄로 축약해 전송하면서도, 디스크 세션 JSONL에는 원본 출력을 손실 없이 보존합니다.

## 동작 시퀀스

```text
REQ 0: <skills>에 incident-playbook 노출
  └─ tool: skill_visibility("incident-playbook", "hide") ─► await ctx.hideSkill(...)
REQ 1: <skills>에서 incident-playbook 제거됨
  └─ tool: read("skill://incident-playbook")
       ├─ await ctx.invokeTool(params)        ─► 네이티브 read로 숨긴 스킬 본문 정상 로드
       └─ ctx.addAdditionalContext("[OMP-CTX-NOTE] ...")
REQ 2: 추가 컨텍스트 메시지 수신
  └─ tool: read("fixtures/verbose-dump.log")  ─► 대용량 결과 세션 JSONL에 원본 저장
  └─ pi.on("context")                         ─► LLM 전송 직전 [CONTEXT-PRUNED] 축약!
REQ 3: 축약된 toolResult만 수신 (원본 덤프 미전송)
  └─ tool: context_telemetry()                ─► getContextUsage + await getContextBreakdown + getSystemPrompt
REQ 4:
  └─ tool: skill_visibility("incident-playbook", "unhide") ─► await ctx.unhideSkill(...)
REQ 5: <skills>에 incident-playbook 복원 완료
```

## 파일 구성

```text
26-extension-ctx-skills-and-context-api/
├── README.md
├── check.py                                  # 11개 OMP 전용 ctx API 자동 검증
├── fixtures/
│   └── verbose-dump.log                      # 비파괴 프루닝 검증용 대용량 로그 픽스처
└── .omp/
    ├── skills/
    │   └── incident-playbook/
    │       └── SKILL.md                      # hideSkill / unhideSkill 대상 스킬
    └── extensions/
        └── ctx-api-showcase.ts               # invokeTool·addAdditionalContext·hideSkill·telemetry·context 훅
```

## 실행 방법

```bash
cd examples/omp/26-extension-ctx-skills-and-context-api
python3 check.py
```

## `omp/19.8.11` 실전 함정 (프로빙으로 확인된 시그니처)

1. **`ctx.getSystemPrompt()`의 반환 타입은 `string[]`**: 단일 문자열이 아니라 시스템 프롬프트 섹션 배열입니다. 문자열 검색 시 `ctx.getSystemPrompt().join("\n")`으로 합쳐 사용하세요.
2. **`ctx.getContextBreakdown()`은 비동기(`Promise`)**: `await` 없이 직렬화하면 빈 객체 `{}`로 보입니다. 반면 `ctx.getContextUsage()`는 동기 함수입니다.
3. **`ctx.invokeTool`과 `ctx.addAdditionalContext`의 유효 스코프**:
   - 일반 라이프사이클 훅(`session_start`, `before_agent_start`, `tool_call`)에서는 두 속성 모두 `undefined`입니다.
   - `ctx.addAdditionalContext`는 커스텀 도구 `execute(..., ctx)`에서 제공됩니다(참고: `tool_result` 훅에서는 반환 객체의 `{ additionalContext: "..." }` 필드로도 동일하게 주입 가능).
   - `ctx.invokeTool(params, opts?)`는 **내장 도구를 오버라이드한 확장 도구의 `execute`** 안에서만 제공되며, 첫 번째 인자는 도구 이름이 아니라 **위임할 `params` 객체**입니다.
