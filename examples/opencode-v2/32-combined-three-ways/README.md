# V2-32: 같은 업무, 세 가지 확장 방식 비교 — Skill vs Code Mode MCP vs Plugin Tool

- **난이도**: ★★☆ · **모델**: 불필요(`FakeLLM` 자동 검증) · **기준**: `opencode v2.6.7`

## 목적

v1의 **X1(같은 기능을 3가지 방식으로 구현·비교)** 을 OpenCode v2 아키텍처에 맞게 전면 재설계한 예제입니다.
동일한 실무 작업 — **"릴리스 티켓 상태 검증(`READY`/`BLOCKED`) 및 배포 노트 생성"** — 을 세 개의 독립 프로젝트 폴더에 구현해 실제 `opencode v2.6.7`에서 실행하고 **결정론, 이식성, 도구 가시성, 턴/토큰 효율**을 직접 비교합니다.

- **(a) `a-skill/`**: `.opencode/skills/release-check/SKILL.md` + `scripts/release_validate.py`
- **(b) `b-mcp/`**: 로컬 stdio MCP 서버(`tickets_mcp.py`) + **v2 Code Mode `execute`**
- **(c) `c-plugin/`**: `Plugin.define` + `ctx.tool.transform(reg.add({ id: "release_validate", options: { codemode: false } }))`

## v1 대비 변화와 3가지 방식 핵심 비교

v1에서는 MCP 서버 도구가 늘어날수록 매 LLM 요청마다 모든 도구 JSON 스키마가 그대로 붙어 컨텍스트가 급격히 커졌습니다. **v2에서는 MCP가 Code Mode(`execute`) 뒤로 집약**되어, 도구가 여러 개여도 최상위 도구 목록을 오염시키지 않으며 **단일 `execute` 턴에서 여러 MCP 호출을 배치 실행**할 수 있습니다.

| 비교 항목 | (a) Skill (`a-skill/`) | (b) MCP Code Mode (`b-mcp/`) | (c) Plugin Custom Tool (`c-plugin/`) |
|---|---|---|---|
| **실행 위치** | 모델이 `shell`로 호출하는 Python 스크립트 | 별도 stdio 프로세스(`tickets_mcp.py`) | opencode 런타임 내부(in-process, Bun) |
| **모델 도구 목록 노출** | `skill` 도구만 상시 노출(본문은 점진적 로드) | `execute` 1개만 노출(`tickets_*` 개별 스키마 비노출) | `options: { codemode: false }` 시 `release_validate` 직접 노출 |
| **배치 처리 효율** | 릴리스 2개 검증 시 `skill` + `shell` 2회(총 3턴) | **단일 `execute` 1턴에서 2개 릴리스 동시 검증** | `release_validate` 2회 호출(2턴, `codemode: true`면 1턴 가능) |
| **타 하네스 이식성** | 높음(`SKILL.md` + 스크립트 폴더 복사) | **최고**(표준 MCP JSON-RPC 프로토콜) | 낮음(OpenCode v2 전용 `@opencode/plugin`) |
| **의존성/기동 지연** | 외부 패키지 0 | Python 표준 라이브러리 0 | v2 내장 `@opencode/plugin`(v1과 달리 npm 설치 지연 0) |
| **권장 용도** | 팀 절차·체크리스트·기존 CLI 래핑 | 사내/외부 API 연동, 다수 도구 배치 조합 | 저지연 인프로세스 도구, 훅/권한/VCS와 결합된 기능 |

## 파일 구성

```
32-combined-three-ways/
├── README.md
├── check.py                                           # 3방식 실전 실행 + 결정론/가시성 비교 (9 checks)
├── a-skill/                                           # (a) Skill-only
│   └── .opencode/skills/release-check/
│       ├── SKILL.md                                   # 절차 및 출력 규칙
│       ├── tickets.json                               # 릴리스 티켓 데이터 사본
│       └── scripts/release_validate.py                # 결정적 검증 + 배포 노트 생성 CLI
├── b-mcp/                                             # (b) MCP + Code Mode execute
│   ├── opencode.jsonc                                 # mcp.servers.tickets
│   ├── tickets_mcp.py                                 # stdio MCP 서버 (list_releases, validate_release)
│   └── tickets.json
└── c-plugin/                                          # (c) Plugin Custom Tool
    ├── .opencode/plugins/release-tool.ts              # ctx.tool.transform 으로 release_validate 등록
    └── tickets.json
```

검증 대상 데이터(`tickets.json`)는 두 가지 릴리스를 포함합니다.
- **`v2.8.0` (`READY`)**: 티켓 3건(`REL-301..303`) 모두 `status=done`, `qa_signed=true` → 배포 가능 + 배포 노트 생성
- **`v2.9.0-rc1` (`BLOCKED`)**: `REL-304`(`P0`, `in_progress`, `qa_signed=false`), `REL-305`(`P1`, `done`, `qa_signed=false`) → 블로커 2건으로 배포 차단

## 실행 방법

```bash
cd examples/opencode-v2/32-combined-three-ways
python3 check.py
```

각 폴더에서 개별적으로 실행해 차이를 체감할 수도 있습니다.

```bash
(cd a-skill  && opencode --standalone run --auto "v2.8.0과 v2.9.0-rc1 릴리스 검증해 줘")
(cd b-mcp    && opencode --standalone run --auto "v2.8.0과 v2.9.0-rc1 릴리스 검증해 줘")
(cd c-plugin && opencode --standalone run --auto "v2.8.0과 v2.9.0-rc1 릴리스 검증해 줘")
```

## 기대 결과

`python3 check.py` 실행 시 9개 항목이 모두 `[PASS]`로 통과하며, 세 방식의 출력 배포 노트가 한 글자도 다르지 않고 100% 일치함을 증명합니다.

```markdown
# Release v2.8.0 — READY
- Target date: 2026-12-31
- Total tickets: 3 (Blockers: 0)
## Changes
- [feature] REL-301: 결제 웹훅 멱등성 키 도입 (@kim)
- [fix] REL-302: 장바구니 동시 수정 경쟁 조건 해결 (@lee)
- [chore] REL-303: Redis 커넥션 풀 타임아웃 3s -> 5s 상향 (@park)
```

또한 마지막에 각 방식의 모델 도구 개수와 스키마 크기를 출력합니다.
- `a-skill`: 커스텀 도구 스키마 0 추가 (`skill` + `shell` 활용)
- `b-mcp`: `tickets_*` 개별 도구가 최상위 도구 목록에 나타나지 않고 `execute` 1개로 집약되며, 1회 `execute` 호출로 2개 릴리스를 동시 검증
- `c-plugin`: `release_validate`가 모델 최상위 도구 목록에 직접 노출

## 실전 함정 및 주의사항

1. **Skill 방식은 `shell` 권한이 필요합니다.**
   정책(`permissions`)이나 읽기 전용 에이전트에서 `shell`이 `deny`되어 있으면 스킬이 지시한 검증 스크립트를 실행할 수 없습니다. 반면 MCP(`execute`)와 Plugin Tool(`release_validate`)은 `shell`을 전면 차단한 환경에서도 안전하게 동작합니다.
2. **Plugin Tool의 `options.codemode` 기본값에 주의하세요.**
   v2 `ctx.tool.transform`으로 등록한 도구를 모델 최상위 도구 목록에 직접 노출하려면 `options: { codemode: false }`를 명시해야 합니다.
3. **MCP Code Mode 응답 래핑 구조**:
   `execute` 안에서 `await tools.tickets.validate_release(...)`가 반환하는 값은 MCP 서버의 `content` 텍스트를 그대로 반환할 수도 있고 파싱된 객체일 수도 있으므로, 호출 코드나 후처리에서 `JSON.parse` / 구조 정규화를 명확히 다루는 것이 안전합니다.
4. **결정론은 "프롬프트"가 아니라 "코드"에서 나옵니다.**
   세 방식 모두 릴리스 판정(`READY`/`BLOCKED`)과 마크다운 서식을 LLM에 맡기지 않고 코드(스크립트 / MCP 서버 / 플러그인)로 고정했기 때문에 100% 동일한 출력이 보장됩니다.
