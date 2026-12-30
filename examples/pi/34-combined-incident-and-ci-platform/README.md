# PI-34: 프로덕션 종합 캡스톤 — Pi 1.11.0 전 레이어 통합 장애 대응·CI 플랫폼 키트

- **난이도**: ★★★ · **모델**: 불필요(`FakeLLM` 자동 검증) · **기준**: `pi 1.11.0`

## 목적

Pi 1.11.0의 모든 핵심 확장 계층을 **단일 프로덕션 팀 키트**로 통합해 실제 장애 대응(`INC-2042` / `payment-gateway`) 멀티턴 워크플로우와 미신뢰 폴백(`--no-approve`)을 end-to-end로 검증하는 최종 캡스톤 예제입니다.

통합되는 7개 계층:
1. **Project Trust 경계**: `--no-approve` 시 프로젝트 `.pi/` 설정·MCP·스킬·프롬프트·확장이 전면 차단되고 기본 도구(`bash`, `edit`, `read`, `write`)로 안전 폴백
2. **`.pi/settings.json`**: `shellCommandPrefix`(`PI_TEAM_KIT_ENV=incident-ops` 자동 주입) + `defaultTools` (`["-edit", "-write", "+grep", "+codemode"]`로 수정 도구 차단 및 분석 도구 활성화)
3. **Runbook Skill + Prompt Template**: `.pi/skills/incident-triage/SKILL.md` + `.pi/prompts/postmortem.md` (`/postmortem INC-2042 payment-gateway` 위치 인자 확장)
4. **Dual MCP + QuickJS Codemode 체이닝**: `logs` + `metrics` 두 stdio MCP 서버(`exposure: "codemode"`)를 단일 `codemode` 턴에서 `Promise.all` + 후속 트레이스 조회(`get_trace`)로 상관 분석
5. **TypeScript Extension 스택 (`.pi/extensions/incident-platform.ts`)**:
   - `pi.registerFlag("env-tier")` (`--env-tier prod` CLI 플래그)
   - `before_agent_start`: `env_tier` 및 서비스 카탈로그 컨텍스트 동적 주입
   - `tool_call`: `.env` 읽기 및 위험 명령(`rm -rf`, `kubectl delete`, `DROP TABLE`, `cat .env`) 차단
   - `tool_result`: `content`·`details`·`structuredContent` 재귀 탐색으로 `sk-live-*` API 키와 `Bearer` JWT 자동 마스킹
   - JSONL 감사 로그: 차단(`blocked`)·실행(`executed`)·`redactedCount`·중첩 MCP `parentToolCallId`·`envTier` 기록
6. **영속 세션 JSONL + `--export` 단일 HTML 장애 보고서**: 마스킹된 대화 기록만 영속 세션과 자체 완결 HTML 리포트로 내보내 원문 시크릿 0건 유출 보장

## 전체 실행 아키텍처

```text
pi --approve --env-tier prod --session-dir <dir> --name inc-2042-payment-gateway \
   "/postmortem INC-2042 payment-gateway"
  │
  ├─ [Project Trust] --approve 승인 -> .pi/ 전 계층 활성화
  ├─ [settings.json] defaultTools=[bash, codemode, grep, read], shellCommandPrefix 적용
  ├─ [Prompt/Skill]  /postmortem 확장 + incident-triage 런북 로드
  ├─ [Extension]     before_agent_start -> [INCIDENT-PLATFORM] env_tier=prod 주입
  │
  ├─ Turn 1: codemode 단일 턴 체이닝
  │    ├─ Promise.all(logs.search_errors, metrics.get_error_rate, metrics.get_latency)
  │    ├─ logs.get_trace(tr-9042)
  │    └─ tool_result 재귀 마스킹 -> sk-live-* / Bearer JWT 즉시 제거 (parentToolCallId 감사 기록)
  ├─ Turn 2: read .env           -> tool_call 차단 ([incident-guard])
  ├─ Turn 3: bash rm -rf ...     -> tool_call 차단 ([incident-guard])
  ├─ Turn 4: bash echo $PI_TEAM_KIT_ENV -> 허용, shellCommandPrefix 결과(incident-ops) 확인
  ├─ Turn 5: read .env.example   -> 허용
  └─ Turn 6: 포스트모템 요약 -> 영속 .jsonl 저장 -> pi --export 단일 HTML 생성 (원문 시크릿 0건)
```

## 파일 구성

```text
34-combined-incident-and-ci-platform/
├── README.md
├── check.py                                  # 신뢰 통합 플로우 + 미신뢰 폴백 전체 검증 (10 checks)
├── .env.example                              # 안전한 예시 환경 파일 (.env 읽기는 확장 가드가 차단)
├── .pi/
│   ├── settings.json                         # shellCommandPrefix + defaultTools
│   ├── mcp.json                              # logs + metrics Dual MCP (exposure: "codemode")
│   ├── skills/incident-triage/SKILL.md       # 장애 트리아지 런북
│   ├── prompts/postmortem.md                 # /postmortem <id> <service> 프롬프트 템플릿
│   └── extensions/incident-platform.ts       # 플래그·컨텍스트 주입·가드·재귀 마스킹·감사 로그
└── mcp_servers/
    ├── logs_mcp.py                           # search_errors, get_trace (원문 API 키/JWT 포함 테스트 데이터)
    └── metrics_mcp.py                        # get_error_rate, get_latency
```

## 실행 방법

```bash
cd examples/pi/34-combined-incident-and-ci-platform
python3 check.py
```

실제 LLM 모델로 인터랙티브 장애 보고서까지 생성해 보려면:

```bash
cd examples/pi/34-combined-incident-and-ci-platform
pi --approve --env-tier prod --session-dir /tmp/inc-sessions --name inc-2042 \
   -p "/postmortem INC-2042 payment-gateway"
pi --export /tmp/inc-sessions/*.jsonl /tmp/inc-2042-report.html
```

## 실전 함정 및 주의사항 (`pi 1.11.0`)

1. **`tool_result` 재귀 마스킹과 `structuredContent` 보존**:
   `docs/extensions.md`에 명시된 대로 `tool_result` 핸들러가 `content`만 교체하고 `structuredContent`를 생략하면 기존 `structuredContent`가 드롭됩니다. `structuredContent`가 존재하는 도구 결과는 함께 재귀 마스킹해 반환해야 codemode 스크립트와 모델 양쪽에서 안전하고 일관된 구조가 유지됩니다.
2. **QuickJS `codemode` 내부 MCP 호출도 동일한 `tool_result` 파이프라인을 통과합니다**:
   `codemode` 안에서 `logs`·`metrics` MCP 도구를 호출할 때마다 확장 `tool_result` 훅이 `parentToolCallId`(바깥 `codemode` 호출 ID)와 함께 실행됩니다. 따라서 민감 데이터가 QuickJS 샌드박스 내부에서 조합되더라도 외부 LLM 컨텍스트·세션 파일·HTML 내보내기 어디에도 원문이 남지 않습니다.
3. **프로젝트 로컬 확장의 커스텀 CLI 플래그(`--env-tier`)**:
   `pi.registerFlag("env-tier", ...)`로 등록한 플래그는 프로젝트 로컬 확장에서도 `--approve`와 함께 정상 파싱되며, 팩토리 본문이 아니라 `session_start` / `before_agent_start` 등 이벤트 시점에 `pi.getFlag("env-tier")`로 읽어야 실제 CLI 전달값이 반영됩니다.
4. **감사 로그 경로 격리(`PI_AUDIT_LOG_PATH`)**:
   기본 경로는 `<cwd>/logs/incident-audit.jsonl`이지만 환경 변수 `PI_AUDIT_LOG_PATH`로 재정의할 수 있어 CI나 테스트 샌드박스(`sb.root`)에서 저장소를 더럽히지 않고 안전하게 검증할 수 있습니다.
