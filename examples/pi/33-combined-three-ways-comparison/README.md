# PI-33: 같은 업무, Pi의 세 가지 확장 방식 비교 — Skill vs QuickJS Codemode MCP vs TypeScript Extension

- **난이도**: ★★☆ · **모델**: 불필요(`FakeLLM` 자동 검증) · **기준**: `pi 1.11.0`

## 목적

[OpenCode v2-32](../../opencode-v2/32-combined-three-ways/)와 대응되는 Pi 종합 비교 예제입니다.
동일한 실무 작업 — **릴리스 준비 상태 4종 감사(GA SemVer 버전, `CHANGELOG.md` 항목, `test-report.json` 테스트 통과, `src/` 시크릿 유출 검사)** — 를 Pi 1.11.0의 세 가지 확장 메커니즘으로 독립 구현하고, **결정론적 결과 동일성·도구 수·`tools` JSON 스키마 바이트 크기·LLM 턴 수**를 실측 비교합니다.

- **Way 1 (`a-skill/`)**: `.pi/skills/release-audit/SKILL.md` + `scripts/release_audit.py` (`bash` 실행)
- **Way 2 (`b-codemode-mcp/`)**: `.pi/mcp.json` (`exposure: "codemode"`) + 6개 도구 stdio MCP 서버(`release_audit_mcp.py`)
- **Way 3 (`c-extension/`)**: `.pi/extensions/release-audit.ts` (`pi.registerTool({ name: "release_audit", ... })`)

## `pi 1.11.0` 실측 비교표

`python3 check.py`를 실제 `pi 1.11.0`에서 실행해 얻은 측정 결과입니다(`fixture/`의 `v2.4.0-ready`·`v2.5.0-broken` 2개 릴리스 동시 감사 기준).

| 비교 항목 | Way 1: Skill (`a-skill/`) | Way 2: Codemode MCP (`b-codemode-mcp/`) | Way 3: TS Extension (`c-extension/`) |
|---|---|---|---|
| **노출 도구 수 (`req.tools`)** | **4개** (`bash`, `edit`, `read`, `write`) | **5개** (+`codemode`, 6개 MCP 도구 비노출) | **5개** (+`release_audit`) |
| **`tools` JSON 스키마 크기** | **2,956 B** (추가 스키마 0 B) | **4,767 B** (+1,811 B 고정, MCP 도구 증가해도 일정) | **3,369 B** (+413 B, TypeBox 스키마 1개) |
| **2개 릴리스 감사 LLM 턴 수** | 3턴 (`bash` × 2 + 최종 응답) | **2턴** (`codemode` `Promise.all` 1회 + 최종 응답) | 3턴 (`release_audit` × 2 + 최종 응답) |
| **실행 경계** | `bash` 서브프로세스 (Python) | 별도 stdio MCP 프로세스 + QuickJS 샌드박스 | Pi 런타임 인프로세스 (jiti/Bun, 기동 지연 최소) |
| **표준 이식성** | 높음 (`SKILL.md` + 스크립트 복사) | **최고** (표준 MCP JSON-RPC 서버) | 낮음 (Pi 전용 `ExtensionAPI`) |
| **권장 선택 기준** | 팀 체크리스트·기존 CLI 래핑·스키마 최소화 | 도구가 많은 사내 API 연동·다중 호출 배치 조합 | 저지연 인프로세스 도구·훅(`tool_call`/`tool_result`) 결합 |

## 파일 구성

```text
33-combined-three-ways-comparison/
├── README.md
├── check.py                                           # 3방식 실행·결정론 일치·스키마/턴 실측 비교 (11 checks)
├── fixture/                                           # 세 방식이 공유하는 동일 검증 픽스처
│   ├── v2.4.0-ready/                                  # PASS (GA 2.4.0, CHANGELOG 일치, 42/42 통과, 유출 0)
│   └── v2.5.0-broken/                                 # FAIL (non-GA 2.5.0-draft, CHANGELOG 누락, 3실패, sk-live 유출)
├── a-skill/
│   └── .pi/skills/release-audit/
│       ├── SKILL.md
│       └── scripts/release_audit.py
├── b-codemode-mcp/
│   ├── .pi/mcp.json                                   # exposure: "codemode"
│   └── release_audit_mcp.py                           # 6개 도구 stdio MCP 서버
└── c-extension/
    └── .pi/extensions/release-audit.ts                # TypeBox 기반 release_audit 커스텀 도구
```

## 실행 방법

```bash
cd examples/pi/33-combined-three-ways-comparison
python3 check.py
```

각 폴더에서 실제 모델로 직접 비교해 볼 수도 있습니다.

```bash
(cd a-skill        && pi --approve -p "/skill:release-audit v2.4.0-ready와 v2.5.0-broken 감사")
(cd b-codemode-mcp && pi --approve -p "release-auditor MCP로 v2.4.0-ready와 v2.5.0-broken 감사")
(cd c-extension    && pi --approve -p "release_audit 도구로 v2.4.0-ready와 v2.5.0-broken 감사")
```

## 실전 선택 가이드 및 주의사항

1. **Skill은 초기 `tools` 스키마가 가장 작지만 `bash` 의존성이 있습니다**:
   읽기 전용/제한된 환경에서 `bash`를 제거하면 스크립트를 실행할 수 없습니다. 반대로 Codemode MCP와 TS Extension은 `bash` 없이도 안전하게 동작합니다.
2. **Codemode MCP는 도구가 많을수록·배치 호출이 많을수록 빛납니다**:
   `codemode` 자체의 스키마(+1,811 B)는 단일 확장 도구(+413 B)보다 크지만, MCP 서버에 도구가 6개·30개·100개로 늘어나도 `req.tools` 크기가 더 이상 커지지 않으며, `Promise.all`로 여러 호출을 1턴에 끝낼 수 있습니다.
3. **TS Extension은 훅 생태계와 직결됩니다**:
   단순 도구 등록을 넘어 `tool_call` 차단, `tool_result` 마스킹, `pi.registerFlag`, `pi.appendEntry` 세션 영속화까지 한 번에 엮어야 한다면 Extension이 최적입니다.
4. **결정론은 3방식 모두 코드에서 보장됩니다**:
   세 방식 모두 판정 로직을 LLM 추론에 맡기지 않고 코드에 고정했기 때문에 `a_pass == b_pass == c_pass`와 `a_fail == b_fail == c_fail`이 100% 일치합니다.
