# V2-33: 종합 캡스톤 — 운영 장애 대응 플랫폼 (Runbook Skill + 2종 MCP Code Mode + Security Plugin + Custom Agent)

- **난이도**: ★★★ · **모델**: 불필요(`FakeLLM` 엔드투엔드 자동 검증) · **기준**: `opencode v2.6.7`

## 목적

v1의 **X2(장애 분석 종합 데모)** 를 OpenCode v2.6.7 프로덕션 수준으로 확장한 캡스톤 예제입니다.
하나의 장애 대응 요청(*"payment 서비스 P1 장애 분석 후 포스트모템을 작성해 줘"*)에서 **4개의 확장 레이어**가 각자의 책임을 분담해 협력하는 구조를 실제 실행으로 검증합니다.

1. **Layer 1 — Incident Runbook Skill (`incident-runbook`)**: 조회 순서, 보안 규칙, 포스트모템 템플릿(`templates/postmortem.md`)을 점진적 공개로 제공.
2. **Layer 2 — 2종 MCP 서버 + Code Mode (`alerts` + `status`)**: 읽기 전용 SQLite 경보/배포 DB(`alerts_mcp.py`)와 실시간 서비스 헬스/진단 로그(`status_mcp.py`)를 **단일 `execute` 호출 안에서 교차 조인**.
3. **Layer 3 — Security Plugin (`incident-security.ts`)**: `.env` 접근 차단, `reports/` 바깥 쓰기 및 `..` 경로 탈출 차단, **`execute.after` 시크릿 자동 마스킹**(MCP 진단 로그 속 API 키·Bearer 토큰·DB 비밀번호 포함), 그리고 내부 MCP 호출(`codemode: true`)까지 포함한 JSONL 감사 로그 기록.
4. **Layer 4 — Custom Agent (`incident-responder`)**: `--auto` 모드에서도 `shell` 도구를 원천 차단(`effect: "deny"`)해 셸 우회 가능성을 봉쇄.

## v1 대비 변화와 핵심 아키텍처

| 계층 | v1 X2 (`1.19.5`) | v2 캡스톤 (`2.6.7`) |
|---|---|---|
| 다중 MCP 조회 | 도구 1회 호출 = LLM 1턴(N개 도구 호출 시 왕복 N회) | **단일 `execute` 턴에서 `tools.alerts.*` + `tools.status.*` 4회 호출을 한 번에 조합** |
| 셸 우회 방지 | 플러그인이 `write`/`edit`만 막고 `bash`는 기록만 가능 | `incident-responder` 커스텀 에이전트가 `shell: deny`를 선언적으로 강제 |
| 진단 로그 시크릿 유출 | `output.output` 문자열 치환만 가능, MCP 원형 누락 주의 | `execute.after`가 `ev.result.content[].text`와 `ev.result.output`을 재귀 마스킹해 Code Mode 결과까지 보호 |
| 감사 로그 가시성 | 훅 호출 기록 | 최상위 `execute`뿐 아니라 내부 MCP 호출(`alerts_*`, `status_*`, `codemode: true`)까지 개별 기록 |

## 파일 구성

```
33-combined-incident-response/
├── README.md
├── opencode.jsonc                                  # MCP 2종 등록 (alerts, status)
├── prepare.py                                      # incidents.db (alerts + deploys 테이블) 생성
├── alerts_mcp.py                                   # MCP 1: SQLite 읽기 전용(mode=ro) 경보·배포 서버
├── status_mcp.py                                   # MCP 2: 서비스 SLO·헬스·진단 트레이스 서버(시크릿 포함 시뮬레이션)
├── .env.example                                    # 읽기 허용 템플릿
├── .opencode/
│   ├── agents/
│   │   └── incident-responder.md                   # shell 전면 차단 전담 에이전트
│   ├── skills/incident-runbook/
│   │   ├── SKILL.md                                # 4단계 장애 대응 절차
│   │   └── templates/postmortem.md                 # 포스트모템 보고서 서식
│   └── plugins/
│       └── incident-security.ts                    # .env 가드 + reports/ 범위 가드 + 시크릿 마스킹 + JSONL 감사
└── check.py                                        # 4개 레이어 통합 11개 검증 항목
```

## 실행 방법

```bash
cd examples/opencode-v2/33-combined-incident-response

# 1) 자동 통합 검증 (DB 생성 → 4개 레이어 실행 → 임시 산출물 정리)
python3 check.py

# 2) 직접 대화형으로 실행해 보기
python3 prepare.py
opencode --standalone run --agent incident-responder --auto "payment 서비스 P1 장애 분석 후 포스트모템을 작성해 줘"
```

## 기대 결과

`python3 check.py` 실행 시 11개 항목이 모두 `[PASS]`로 통과합니다.

### 레이어별 협력 흐름

| 순서 | 담당 레이어 | 실행 내용 | 검증 포인트 |
|---|---|---|---|
| 1 | `incident-runbook` (Skill) | 절차·템플릿(`postmortem.md`) 로드 | 점진적 공개로 컨텍스트 최소화 |
| 2 | `alerts` + `status` (MCP) | 단일 `execute`에서 4개 MCP 호출 조합 | 경보·배포·SLO·진단 로그 1턴 교차 분석 |
| 3 | `incident-security` (Plugin) | `execute.after` 재귀 마스킹 + 감사 로그 | API 키·Bearer·DB 암호 원문 차단, `codemode: true` 기록 |
| 4 | `incident-security` + `incident-responder` | `.env`, `reports/../escape.md`, `shell` 차단 | 다중 방어(에이전트 정책 + 플러그인 + DB `mode=ro`) |
| 5 | `write` (`reports/*.md`) | 허용 경로 내 최종 포스트모템 저장 | 규정된 서식과 경로에만 산출물 생성 |

- **DB 읽기 전용 검증**: `incidents.db`의 `mode=ro` 연결에서 `DELETE` 실행 시 `sqlite3.OperationalError`로 차단
- **Agent 정책 검증**: `debug agents`에 `incident-responder` 등록 및 `--auto`에서도 `shell` 호출이 `error` 상태로 거부됨
- **Skill + Code Mode 통합**: 단일 `execute` 호출에서 `ALT-901`(DB 커넥션 풀 고갈), `DEP-41`(`v3.12.0`, 풀 max 40→8 축소), `health=degraded`, `error_rate=18.4%`가 한 번에 교차 조회됨
- **시크릿 마스킹**: `status` MCP 진단 트레이스에 포함된 `sk-live-...`, `Bearer ...`, `postgres://user:pass@` 3종이 `[REDACTED-*]`로 치환되어 LLM 요청 본문에 원문이 전혀 노출되지 않음
- **보안 가드**: `.env` 읽기 차단 + `reports/../escape.md` 경로 탈출 차단 + `reports/2026-12-30-payment-postmortem.md` 정상 작성
- **감사 로그 (`logs/incident-audit.jsonl`)**: `skill`, `execute`, `read`, `write`, 차단 2종(`env-guard`, `reports-scope`), 마스킹 건수(`>= 3`), 그리고 Code Mode 내부 MCP 호출 4종(`alerts_list_alerts`, `alerts_recent_deploys`, `status_get_service_status`, `status_get_diagnostic_trace`, 모두 `codemode: true`)이 빠짐없이 기록됨

## 실전 함정 및 주의사항

1. **Code Mode 내부 MCP 호출과 바깥 `execute` 훅이 모두 `execute.after`를 통과합니다.**
   내부 MCP 호출(`status_get_diagnostic_trace`)에서 이미 마스킹이 수행되므로, `execute` 단계에 도착할 때는 이미 안전해진 상태이거나 이중 방어가 걸립니다. 따라서 `redactedHits`는 내부 호출과 외부 호출 중 실제로 시크릿을 처음 치환한 시점에 집계됩니다.
2. **경로 범위 가드는 반드시 `path.relative`로 검사하세요.**
   단순 문자열 `startsWith("reports/")`는 `reports/../escape.md` 같은 상위 경로 탈출에 뚫립니다. `path.resolve(root, target)` 후 `path.relative(reportsDir, resolved)`가 `..`으로 시작하지 않고 절대 경로도 아님을 확인해야 합니다.
3. **데이터베이스 계층과 에이전트 계층의 이중 방어(Defense in Depth)**:
   MCP 서버에 쓰기 도구를 만들지 않는 것(도구 계층) + SQLite를 `mode=ro` URI로 여는 것(DB 계층) + `incident-responder`에서 `shell`을 막는 것(에이전트 권한 계층) + `incident-security.ts`로 쓰기 경로와 시크릿을 통제하는 것(플러그인 계층)이 겹쳐야 운영 환경에서 안전합니다.
4. **`check.py` 종료 시 자동 정리**: `check.py`는 실행 후 `incidents.db`, `reports/`, `logs/`, 임시 `.env`를 모두 삭제해 저장소를 깨끗하게 유지합니다. 직접 실행할 때는 `python3 prepare.py`를 먼저 실행하세요.
