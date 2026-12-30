# OMP-21: TTSR 심화 메커니즘 — 소스·글롭·에이전트 스코프, `-r` 격리, 설정 튜닝, 실시간 스트림 중단

- **난이도**: ★★★ · **모델**: 불필요(자동 검증은 `omp ttsr` + `FakeLLM` 실시간 스트림) · **기준**: omp/19.8.11

## 무엇을 보여 주나

OMP의 **TTSR(Time-Traveling Stream Rules)** 은 단순한 정적 린터가 아니라, LLM이 응답을 **스트리밍하는 도중** 위반 패턴을 감지하면 즉시 스트림을 중단하고 `<system-interrupt reason="rule_violation" ...>` 규칙을 주입해 재시도시키는 실시간 가드레일입니다.

이 예제는 TTSR의 5가지 심화 축을 단위 테스트(`omp ttsr test`)와 실제 스트림 실행(`FakeLLM`) 양쪽에서 완벽하게 검증합니다.

1. **스트림 소스 분리 (`--source`)**: `text`(최종 텍스트) · `thinking`(추론 스트림) · `tool`(`tool:edit`, `tool:write`, `tool:bash`)이 서로 교차 오탐 없이 격리 평가됨
2. **복합 스코프 (`scope` + `globs` + `agents`)**: `tool:write`이면서 `db/migrations/**/*.sql` 경로이고 `--agent reviewer|scout`인 **3중 교집합**에서만 발동 (`edit`, `src/query.sql`, `main` 에이전트는 통과)
3. **`-r <rule.md>` 단독 테스트**: 프로젝트 `.omp/rules/` 자동 탐색을 완전히 건너뛰고 지정한 단일 규칙 파일만 독립 검증
4. **핵심 설정 키 6종 제어**: `ttsr.enabled`, `ttsr.disabledRules`, `ttsr.contextMode`, `ttsr.interruptMode`, `ttsr.repeatMode`, `ttsr.repeatGap`
5. **실시간 스트림 `<system-interrupt>` 동작 증명**: `discard` vs `keep`, `always` vs `tool-only` vs `prose-only` vs `never`, `once` vs `after-gap`의 차이를 실제 LLM 요청 시퀀스로 확인

### `ttsr.*` 설정 동작 요약 (`omp 19.8.11`)

| 설정 키 | 허용 값 / 기본값 | 실시간 스트림 동작 |
| --- | --- | --- |
| `ttsr.enabled` | `true` / `false` (기본 `true`) | 마스터 스위치. `false`면 모든 실시간 TTSR 중단 비활성화 |
| `ttsr.disabledRules` | 문자열 배열 (기본 `[]`) | 내장 기본 룰 및 프로젝트 룰을 이름 단위로 완전 비활성화 |
| `ttsr.contextMode` | `discard` \| `keep` (기본 `discard`) | `discard`: 위반한 부분 출력을 버리고 인터럽트 주입 / `keep`: 부분 출력을 대화에 남긴 채 주입 |
| `ttsr.interruptMode` | `always` \| `tool-only` \| `prose-only` \| `never` (기본 `always`) | `always`·`tool-only`: 위험 도구 호출을 **실행 전** 즉시 중단 / `prose-only`·`never`: 도구 실행 후 사후 경고 주입 |
| `ttsr.repeatMode` | `once` \| `after-gap` (기본 `once`) | `once`: 세션당 1회만 중단 / `after-gap`: `repeatGap` 메시지 경과 후 재위반 시 재중단 |

## 파일 구성

```text
21-ttsr-sources-globs-and-live-stream/
├── README.md                                이 문서
├── check.py                                 소스·복합 스코프·-r·설정·실시간 스트림 11항목 검증
├── .omp/rules/
│   ├── no-text-placeholder.md               scope: [text] — 응답 텍스트 자리표시자 차단
│   ├── no-thinking-skip-tests.md            scope: [thinking] — 추론 중 테스트 생략 계획 차단
│   ├── migration-write-reviewers.md         scope: [tool:write] + globs + agents:[reviewer, scout]
│   └── no-bash-rm-rf.md                     scope: [tool:bash] — bash rm -rf 실시간 사전 중단
└── standalone-rule/
    └── isolated-token.md                    -r 단독 테스트 전용 외부 규칙
```

## 따라 하기

```bash
cd examples/omp/21-ttsr-sources-globs-and-live-stream

# 1. text vs thinking 소스 격리 확인
omp ttsr test --source text "Draft: TODO_PLACEHOLDER"
omp ttsr test --source thinking "Draft: TODO_PLACEHOLDER"
omp ttsr test --source thinking "Plan: SKIP_TESTS_SHORTCUT"

# 2. tool(write vs edit) + globs + agents 3중 교집합 확인
omp ttsr test --source tool --tool write --path db/migrations/002.sql --agent reviewer "DROP TABLE users;"
omp ttsr test --source tool --tool edit  --path db/migrations/002.sql --agent reviewer "DROP TABLE users;"
omp ttsr test --source tool --tool write --path db/migrations/002.sql --agent main     "DROP TABLE users;"

# 3. 프로젝트 룰을 건너뛰고 단일 규칙만 격리 테스트 (-r)
omp ttsr test -r standalone-rule/isolated-token.md --source text "ISOLATED_FORBIDDEN_TOKEN and TODO_PLACEHOLDER"

# 4. 실시간 스트림(FakeLLM) 포함 전체 11개 항목 자동 검증
python3 check.py
```

## 주의할 점

1. **도구 실행 사전 차단이 필요하다면 `interruptMode`는 `always` 또는 `tool-only` 유지**: `prose-only`나 `never`로 낮추면 `tool:bash` 위반 시 명령이 먼저 실행된 뒤 사후 경고만 주입됩니다.
2. **무한 재시도 루프 방지**: 기본 `repeatMode: once`는 같은 규칙이 한 세션에서 무한 루프를 돌지 않도록 보호합니다. `after-gap`을 켤 때는 `repeatGap`(기본 `10`)을 적절히 설정해 연속 재중단 폭주를 막으세요.
3. **`--agent-name`과 `omp ttsr test --agent`**: 실제 실행에서는 `omp --agent-name reviewer`로 에이전트 이름을 지정하고, 단위 테스트에서는 `omp ttsr test --agent reviewer`로 동일한 `agents:` 스코프를 시뮬레이션합니다.
