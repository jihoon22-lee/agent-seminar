# PI-26: `context` 비파괴 프루닝 · `session_before_compact` 커스텀 요약 · `appendEntry` 상태 복원

- **난이도**: ★★★ · **모델**: 불필요 (`FakeLLM` 자동 검증) · **기준**: `pi 1.11.0`

## 목적

장시간 코딩 세션에서 컨텍스트 창(Context Window)을 능동적으로 관리하고, 프로세스를 재시작해도 확장(Extension)의 내부 상태를 잃지 않게 만드는 Pi 3대 핵심 컨텍스트 API를 하나의 실전 확장에 통합합니다.

1. **`pi.on("context", ...)` (매 요청 전 비파괴 프루닝)**:
   - 가장 최근 `toolResult`는 원문 그대로 유지하되, 임계치(기본 600자)를 초과하는 **이전 턴의 대용량 `toolResult`** 는 LLM 전송 직전에 `[PRUNED-TOOL-RESULT tool=... originalChars=...]` 요약 마커로 압축합니다.
   - 세션 JSONL 파일의 원본 기록은 건드리지 않는 **비파괴(non-destructive)** 변환이며, 변경이 없는 턴에는 `undefined`를 반환해 프롬프트 캐시를 보존합니다.
2. **`pi.on("session_before_compact", ...)` (커스텀 압축 요약기)**:
   - `/compact` 또는 RPC `{"type": "compact", "customInstructions": "..."}` 실행 시 `convertToLlm()`과 `serializeConversation()`으로 요약 대상을 직렬화하고, `{ compaction: { summary, firstKeptEntryId, tokensBefore, details } }`를 반환해 기본 LLM 요약 대신 결정적/커스텀 요약을 세션에 기록합니다.
3. **`pi.appendEntry("custom-state", ...)` + `session_start` (`ctx.sessionManager.getBranch()`)**:
   - LLM 컨텍스트에는 노출되지 않는 확장 전용 상태(`prunedCallIds`, `compactionCount`, `seenTools`, `lastFromExtension`)를 세션 트리에 영속 저장합니다.
   - `--session <path>` 또는 `--continue`로 세션을 재개하면 `session_start`에서 `getBranch()`(전체 엔트리가 아닌 현재 활성 브랜치)만 순회해 상태를 정확히 복원합니다.

## 동작 흐름

```
1차 RPC 세션 (--session-dir <dir>)
  ├─ Turn 1: read(dump.txt) -> 최신 toolResult 원문 유지
  │          read(small.txt) -> context 훅이 이전 dump.txt 결과를 [PRUNED-TOOL-RESULT]로 압축
  ├─ Turn 2: 후속 질문 + tool_execution_end에서 appendEntry("custom-state") 기록
  └─ RPC {"type":"compact"} -> session_before_compact가 [CUSTOM-COMPACTION-SUMMARY] 반환
                             -> session_compact에서 compactionCount=1 영속 저장

2차 / 3차 실행 (--session <file>, --continue)
  └─ session_start -> ctx.sessionManager.getBranch()에서 custom-state 복원
  └─ before_agent_start -> [CUSTOM-STATE restored=true pruned=1 compactions=1 ...] 주입
  └─ 모델 요청에 커스텀 compaction 요약이 자동 포함됨
```

## 파일 구성

```
26-extension-compaction-and-context-hook/
├── README.md
├── check.py                               # RPC 프루닝·압축·JSONL 검증·--session/--continue 복원 13개 항목
├── .pi/
│   ├── settings.json                      # compaction.keepRecentTokens=60 (소규모 세션에서도 compact 트리거)
│   └── extensions/
│       └── context-compactor.ts           # context + session_before_compact + session_compact + appendEntry
└── fixtures/
    ├── dump.txt                           # 프루닝 임계치를 초과하는 진단 덤프(SENTINEL 포함)
    └── small.txt                          # 최신 toolResult로 유지되는 소형 파일
```

## 실행 방법

```bash
cd examples/pi/26-extension-compaction-and-context-hook
python3 check.py
```

## 기대 결과 및 실전 팁

- **`keepRecentTokens` 설정**: 기본값이 `20000` 토큰이므로 짧은 세션에서 수동 `/compact`나 RPC `compact`를 시험할 때는 `.pi/settings.json`에서 `compaction.keepRecentTokens`를 낮춰야 요약 구간이 생성됩니다.
- **`getEntries()` 대신 `getBranch()` 사용**: `/tree` 분기나 되감기를 지원하는 Pi 세션에서는 버려진 브랜치의 `custom` 엔트리가 섞이지 않도록 반드시 `ctx.sessionManager.getBranch()`로 복원해야 합니다.
- **비파괴성 확인**: `check.py`는 3번째 LLM 요청에서는 `OVERSIZED-PAYLOAD-SENTINEL-9911`이 사라졌지만 세션 `.jsonl` 원문에는 그대로 남아 있음을 함께 검증합니다.
