# V2-29: 세션 동적 지시 주입(`ctx.session.instructions`)과 `session`/`aisdk` 훅

- **난이도**: ★★★ · **모델**: 불필요 · **기준**: `opencode v2.6.7` · **v1 대응**: P7(`p7-compaction-context`) + P12(`p12-context-injection`)

## 목적

v1에서는 시스템 프롬프트 동적 주입(`experimental.chat.system.transform`)과 세션 압축 컨텍스트 주입(`experimental.session.compacting`)이 모두 불안정한 `experimental.*` 훅에 의존했습니다.
OpenCode v2(`v2.6.7`)에서는 이 기능들이 정식 **`ctx.session.instructions.entry`**, **`ctx.session.hook`**, **`ctx.aisdk.hook`** API로 승격·재설계되었습니다.

이 예제는 네 가지 핵심 메커니즘을 실제 `opencode v2.6.7` + `FakeLLM` 요청 본문으로 검증합니다.

1. **`ctx.session.instructions.entry` (`put` / `remove` / `list`)**: `prompt` 훅에서 워크스페이스 파일(`.opencode/workspace-context.md`, `.opencode/temp-alert.md`)을 읽어 세션별 동적 지시를 주입·갱신·제거합니다.
2. **`ctx.session.hook("context")`**: 매 메인 LLM 요청 직전에 호출되어 `{ sessionID, model, system, messages, options, agent, tools }`를 검사하고 `ev.system`에 턴별 런타임 블록을 추가합니다.
3. **`ctx.session.hook("compaction")`**: `/compact` 또는 `ctx.session.compact({ sessionID })` 실행 시 `.opencode/compaction-facts.md`의 불변 규칙을 압축 요청의 `ev.system`에 주입합니다.
4. **`ctx.session.hook("title")` & `ctx.aisdk.hook("sdk" | "language")`**: 보조 LLM 호출(제목 생성)과 외부 AI SDK 프로바이더 어댑터 훅의 등록 및 역할을 함께 보여 줍니다.

## v1 대비 변화와 핵심 개념

| 항목 | opencode v1 (P7 + P12) | opencode v2 (`v2.6.7`) |
|---|---|---|
| 세션별 동적 지시 | 없음 (`experimental.chat.system.transform`으로 매번 직접 문자열 조립) | **`ctx.session.instructions.entry.put({ sessionID, key, value })`** → `<context key="...">` 블록으로 자동 렌더링 |
| 매 턴 시스템 프롬프트 가공 | `experimental.chat.system.transform` | **`ctx.session.hook("context", ev => ev.system.push({ type: "text", text }))`** |
| 세션 압축 컨텍스트 주입 | `experimental.session.compacting` (`output.context.push`) | **`ctx.session.hook("compaction", ev => ev.system.push({ type: "text", text }))`** |
| AI SDK 프로바이더 커스터마이징 | 없음 | **`ctx.aisdk.hook("sdk" \| "language", fn, { providerID? })`** |

### `opencode v2.6.7`에서 실증한 `ctx.session.hook` 이벤트 종류

- `"prompt"`: `{ sessionID, messageID, prompt: { text, files }, metadata, delivery }` — 첫 모델 요청 전에 실행되므로 `instructions.entry.put/remove`의 최적 지점입니다.
- `"context"`: `{ sessionID, model, system, messages, options, agent, tools }` — 메인 에이전트 턴의 LLM 요청 조립 시점.
- `"compaction"`: `{ sessionID, model, system, messages, options, agent, tools }` — 세션 압축 요청 조립 시점.
- `"title"`: `{ sessionID, model, system, messages, options }` — 세션 제목 자동 생성 시점.
- `"generate"`: `ctx.session.generate` 호출 시점.

## 파일 구성

```text
29-plugin-session-instructions-and-compaction/
├── README.md                                       # 이 문서
├── .opencode/
│   ├── workspace-context.md                        # prompt 훅이 주입하는 현재 스프린트 작업 맥락
│   ├── compaction-facts.md                         # compaction 훅이 주입하는 압축 불변 사실
│   └── plugins/session-context-hooks.ts            # instructions.entry + session/aisdk 훅 플러그인
└── check.py                                        # FakeLLM 요청 본문 기반 11개 항목 자동 검증
```

## 실행 방법

```bash
cd examples/opencode-v2/29-plugin-session-instructions-and-compaction
python3 check.py
```

대화형으로 확인하려면:

```bash
opencode run --standalone --auto "시스템 프롬프트에 주입된 작업 범위가 무엇인지 한 줄로 답해 줘"
```

## 기대 결과

`FakeLLM`이 실제로 수신한 첫 요청의 `role="system"` 메시지에는 다음 두 블록이 모두 포함됩니다:

```text
<context key="workspace-brief">
# 현재 워크스페이스 작업 맥락
- [WORKSPACE-CTX-V29] 현재 스프린트 범위는 결제 웹훅 재시도 모듈(src/webhooks/)만 수정됩니다.
...
</context>
...
[CONTEXT-HOOK-V29] turn=1 agent=build model=echo alertActive=true
```

`python3 check.py` 실행 결과:

```text
[PASS] 1차 실행(동적 지시 + 임시 경보) 정상 종료
[PASS] ctx.session.instructions.entry.put('workspace-brief')가 첫 LLM 요청 system 프롬프트에 <context> 태그로 도착
[PASS] 임시 경보(temp-alert) 항목도 첫 LLM 요청 system 프롬프트에 함께 주입됨
[PASS] ctx.session.hook('context')가 주입한 [CONTEXT-HOOK-V29] 마커(alertActive=true)가 첫 LLM 요청에 도착
[PASS] 로그에 session.prompt, session.context, session.title 및 aisdk.registered(sdk/language) 기록됨
[PASS] 2차 실행(--session 재개 + 지시 제거) 정상 종료
[PASS] 재개 세션에서 instructions.entry.remove('temp-alert')가 엔트리 목록에서 제거되고 context 훅은 alertActive=false 즉시 반영
[PASS] 새 세션에서는 갱신된 [WORKSPACE-CTX-UPDATED]가 주입되고 삭제된 [TEMP-ALERT-V29]는 시스템 프롬프트에 없음
[PASS] 4차 실행(세션 압축 트리거) 정상 종료
[PASS] ctx.session.compact() 실행으로 ctx.session.hook('compaction')이 호출되고 compaction-facts.md가 주입됨
[PASS] 압축 훅이 주입한 [COMPACTION-FACT-V29] 마커가 실제 FakeLLM 요청 본문에 도착함
== 11 checks, 0 failed, 0 warnings
```

## 실전 함정과 주의사항

1. **`ctx.session.instructions.entry.put`의 필수 키는 `{ sessionID, key, value }`입니다**:
   `content`나 `text`가 아니라 반드시 **`value`**여야 합니다. 누락 시 `SchemaError(Missing key at ["value"])`가 발생합니다.
2. **`instructions.entry`의 세션 접두사 스냅샷 vs `session.hook("context")`의 실시간 반영**:
   v2.6.7에서는 기존 세션(`--session`)에 `instructions.entry.remove/put`을 호출하면 `list()` 저장소는 즉시 갱신되지만, 이미 시작된 세션의 `<context>` 시스템 접두사는 프롬프트 캐시 안정성을 위해 첫 스냅샷을 유지합니다(새 세션부터 변경분 반영). 반면 매 턴 즉시 바뀌어야 하는 실시간 상태(예: `alertActive=false`)는 `ctx.session.hook("context")`의 `ev.system.push({ type: "text", text })`로 주입하면 재개 세션에서도 즉시 반영됩니다.
3. **`ev.system` 항목은 문자열이 아니라 `{ type: "text", text: "..." }` 객체입니다**:
   v1의 `output.system.push("문자열")`과 달리 v2의 `session.hook("context" | "compaction")`에서는 `ev.system`이 `{ type: "text", text: string }` 배열입니다.
4. **`ctx.aisdk.hook("sdk" | "language")`가 호출되는 시점**:
   v2.6.7은 `@ai-sdk/openai-compatible` 같은 주요 표준 프로바이더를 자체 내장 어댑터(`@opencode/ai/providers/openai-compatible`)로 처리합니다. 따라서 `ctx.aisdk.hook("sdk" | "language")`는 `gitlab-ai-provider`, `sap-ai-core` 등 외부 `aisdk:` 어댑터 패키지를 커스터마이징할 때 호출되며, 모든 모델 공통의 프롬프트·메시지·옵션 제어에는 `ctx.session.hook("context" | "compaction")`과 `ctx.session.instructions.entry`를 사용해야 합니다.
