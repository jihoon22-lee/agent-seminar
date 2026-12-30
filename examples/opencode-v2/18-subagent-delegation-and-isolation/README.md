# V2-18: 서브에이전트 위임(`subagent` 도구)과 읽기 전용 권한 격리

- **난이도**: ★★★ · **모델**: 불필요(자동 검증은 `FakeLLM` 사용) · **기준**: opencode `v2.6.7`

## 무엇을 보여 주나

큰 저장소를 감사하거나 독립된 서브태스크를 맡길 때, 주 에이전트(`build`)가 모든 파일 내용을 자신의 컨텍스트에 직접 쌓으면 토큰이 금세 오염되고 권한 경계도 흐려집니다. OpenCode v2에서는 `.opencode/agents/<name>.md`에 `mode: subagent` 전용 에이전트를 선언하고, 주 에이전트가 **`subagent` 도구**로 독립된 자식 세션에 작업을 위임할 수 있습니다.

이 예제는 실제 `opencode v2.6.7` 바이너리에서 다음 핵심 동작을 검증합니다.

1. `.opencode/agents/auditor.md`에 `mode: subagent`와 `write`/`edit`/`shell` `deny` 정책을 정의해 `debug agents` 등록 확인
2. 모델에 노출되는 v2 `subagent` 도구 스키마(`agent`, `description`, `prompt` 필수 + 선택 `sessionID`/`model`, `Available subagents:` 목록 자동 주입) 검사
3. **비동기 백그라운드 위임**: `subagent` 호출이 즉시 `sessionID`를 반환하고, 자식 세션 종료 후 `<background-result kind="subagent" state="completed">` 메시지로 부모를 자동 깨우는 전체 흐름 검증
4. **이중 권한 격리**: `write`/`edit`/`shell`이 `deny`된 자식 세션은 **도구 스키마 자체에서 해당 도구가 제거**되며, 모델이 강제로 호출해도 런타임이 오류로 차단하는 반면 `read`만 안전하게 허용됨을 증명

## v1 대비 변화와 핵심 개념

| 구분 | v1 (`task` 도구) | v2 (`subagent` 도구, `v2.6.7`) |
| --- | --- | --- |
| 도구 이름 | `task` | **`subagent`** |
| 필수 인자 | `subagent_type`, `description`, `prompt` 등 | **`agent`**, **`description`**, **`prompt`** (선택: `sessionID`, `model`) |
| 실행 방식 | 동기 블로킹(자식이 끝날 때까지 도구 호출 대기) | **비동기 백그라운드**: 호출 즉시 `sessionID` 반환 → 부모 턴 종료 시 `background_wait` → 완료 시 `<background-result kind="subagent">`로 부모 재기동 |
| 이어가기(후속 지시) | 제한적 | 반환된 `sessionID`(`^ses`)를 다시 넘겨 기존 자식 세션에 후속 지시 가능 |
| `deny` 도구 격리 | 실행 시점 정책 거부 중심 | `resource: "*"` 전면 `deny` 시 **자식 LLM의 `tools` 스키마에서 아예 제거** + 강제 호출 시 `No tool named "..."` 실행 차단 |

### 비동기 위임 시퀀스

```text
부모(build)                     opencode v2 런타임                    자식(auditor, 읽기 전용)
   |-- subagent(agent=auditor) --->|                                         |
   |<-- 즉시 반환(sessionID) ------|--- 새 자식 세션 기동(write/shell 제거) ->|
   |-- "위임 완료, 대기" (턴 종료)->|  (JSONL: background_wait 이벤트)        |-- read(config-audit.yaml)
   |                               |<-- 감사 보고서 완료 --------------------|
   |<-- <background-result> -------|                                         |
   |-- 최종 요약 응답 (종료) ----->|                                         |
```

## 파일 구성

```text
18-subagent-delegation-and-isolation/
├── README.md                        이 문서
├── .opencode/agents/auditor.md      mode: subagent 읽기 전용 보안·설정 감사 에이전트 정의
├── sample/config-audit.yaml         의도된 취약점 3건이 포함된 운영 설정 샘플
└── check.py                         등록·스키마·비동기 위임·이중 격리·결과 회수 9항목 자동 검증
```

## 실행 방법

### 1. 자동 검증 실행 (권장, 모델 불필요)

```bash
cd examples/opencode-v2/18-subagent-delegation-and-isolation
python3 check.py
```

### 2. CLI로 에이전트 등록 확인 및 실제 모델 실행

```bash
cd examples/opencode-v2/18-subagent-delegation-and-isolation

# 1) auditor가 mode: subagent로 등록되고 write/edit/shell이 deny인지 확인
opencode --standalone debug agents

# 2) 주 에이전트(build)에게 auditor 위임을 요청
opencode --standalone run --auto "auditor 서브에이전트에게 sample/config-audit.yaml 보안 감사를 위임하고 결과를 요약해줘"
```

## 기대 결과

`python3 check.py` 실행 시 9개 검증이 모두 통과합니다.

```text
[PASS] 1) debug agents에 커스텀 에이전트 auditor가 mode='subagent'와 write/edit/shell deny로 등록됨
[PASS] 2) subagent 위임 포함 opencode run 정상 종료(rc==0)
[PASS] 3) 모델에 전달된 도구 스키마가 v2 'subagent'(agent/description/prompt 필수, auditor 노출)임
[PASS] 4) subagent 호출이 비동기로 즉시 반환되어 sessionID와 <background-result> 안내를 전달
[PASS] 5) 권한 격리(스키마 수준): auditor 자식 세션의 도구 목록에서 write/edit/shell이 제거되고 read는 유지
[PASS] 6) 권한 격리(실행 차단): auditor의 shell·write 강제 호출이 모두 오류로 차단되고 파일이 생성되지 않음
[PASS] 7) auditor 자식 세션에서 read 도구로 config-audit.yaml(AUDIT-TARGET-V2-18) 정상 열람
[PASS] 8) 부모 세션이 <background-result kind="subagent" ... state="completed">로 auditor 보고를 수신
[PASS] 9) JSONL 이벤트 스트림에 background_wait 대기와 최종 부모 요약(PARENT-SUMMARY-OK) 포함
== 9 checks, 0 failed, 0 warnings
```

## 실전 함정 및 주의사항

1. **`mode: subagent` vs `mode: primary`**: `mode: subagent`로 선언된 에이전트는 `subagent` 도구의 `Available subagents:` 목록에 자동 등재됩니다. 사용자가 직접 `--agent <name>`으로 최상위 세션을 열 용도라면 `mode: primary`를 쓰세요(예제 `V2-13` 참고).
2. **부모가 폴링하거나 `sleep`하지 않도록 주의**: v2 `subagent` 도구 설명에도 명시되어 있듯, 부모는 `subagent` 호출 후 다른 독립 작업을 하거나 응답을 마치고 대기해야 합니다. `opencode run`은 실행 중인 백그라운드 자식이 모두 완료될 때까지(`background_wait`) 자동으로 대기한 뒤 부모에게 `<background-result>`를 전달합니다.
3. **FakeLLM 테스트 작성 시 동시성 주의**: 부모와 자식이 동시에 같은 `FakeLLM`에 요청을 보낼 수 있으므로, 단일 큐(`script=[...]`) 대신 `check.py`의 `SubagentRoutingFakeLLM`처럼 시스템 프롬프트로 부모·자식 요청을 라우팅하면 100% 결정적인 테스트를 작성할 수 있습니다.
4. **자식 세션은 부모 대화 이력을 공유하지 않습니다**: 새 `sessionID` 없이 띄운 서브에이전트는 백지 상태에서 시작하므로, `prompt`에 대상 파일 경로와 기대 출력 형식을 구체적으로 적어 넘겨야 합니다.
