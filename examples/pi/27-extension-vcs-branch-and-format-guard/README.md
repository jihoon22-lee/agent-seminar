# PI-27: Git 보호 브랜치 가드 · Python/JSON 문법 검증 & 확장 간 `pi.events` 감사 버스

- **난이도**: ★★☆ · **모델**: 불필요 (`FakeLLM` 자동 검증) · **기준**: `pi 1.11.0`

## 목적

단일 확장 파일에 모든 책임을 몰아넣지 않고, **서로 다른 두 확장 파일**이 Pi의 공유 이벤트 버스(`pi.events`)로 느슨하게 결합해 동작하는 실전 엔지니어링 패턴을 보여줍니다.

1. **`.pi/extensions/01-branch-and-format.ts`** (정책 집행 + 문법 피드백):
   - `tool_call` 훅에서 `pi.exec("git", ["rev-parse", "--abbrev-ref", "HEAD"])`로 현재 브랜치를 조회해 보호 브랜치(`main`, `master`; `PI_PROTECTED_BRANCHES`로 조정 가능)에서의 `write`/`edit`를 즉시 차단합니다. (`read` 같은 읽기 도구는 허용)
   - `tool_result` 훅에서 `feature/*` 등 허용 브랜치에 작성·편집된 `.py` 파일은 `python3` `ast.parse`로(바이트코드 `__pycache__` 생성 없이), `.json` 파일은 `JSON.parse`로 검증해 `[FORMAT-GUARD:OK]` 또는 `[FORMAT-GUARD:ERROR]` 피드백을 모델이 받는 도구 결과에 덧붙입니다.
   - 모든 차단/허용/린트 결과를 `pi.events.emit("guard:event", ...)`로 발행합니다.
2. **`.pi/extensions/02-audit-listener.ts`** (감사 로그 구독자):
   - 정책 로직을 전혀 알지 못한 채 `pi.events.on("guard:event", ...)`만 구독해 `PI_AUDIT_LOG` 경로에 순번(`seq`)이 포함된 구조화 JSONL 감사 로그를 기록합니다.

## 확장 간 아키텍처

```
[LLM tool call: write / edit]
        │
        ▼
01-branch-and-format.ts
  ├─ tool_call  ──► pi.exec("git", ["rev-parse", "--abbrev-ref", "HEAD"])
  │                  ├─ main/master ──► { block: true } + emit("guard:event", branch_blocked)
  │                  └─ feature/*   ──► 허용            + emit("guard:event", branch_allowed)
  └─ tool_result ─► .py (ast.parse) / .json (JSON.parse)
                     ├─ 오류 ──► [FORMAT-GUARD:ERROR] 추가 + emit("guard:event", lint_error)
                     └─ 정상 ──► [FORMAT-GUARD:OK] 추가    + emit("guard:event", lint_ok)
                                                                      │
                                                    pi.events 버스 ───┘
                                                                      ▼
                                                        02-audit-listener.ts
                                                          └─► PI_AUDIT_LOG (JSONL)
```

## 파일 구성

```
27-extension-vcs-branch-and-format-guard/
├── README.md
├── check.py                                  # 격리 임시 Git 저장소 기반 12개 시나리오 검증
└── .pi/
    └── extensions/
        ├── 01-branch-and-format.ts           # 브랜치 가드(pi.exec) + 문법 검증 + 이벤트 발행
        └── 02-audit-listener.ts              # pi.events 구독 + JSONL 감사 로그 기록
```

## 실행 방법

```bash
cd examples/pi/27-extension-vcs-branch-and-format-guard
python3 check.py
```

실제 프로젝트에서 사용하려면:

```bash
PI_AUDIT_LOG=/tmp/pi-vcs-audit.jsonl pi --approve
```

## 기대 결과

`python3 check.py`는 샌드박스(`sb.root`) 안에 임시 Git 저장소를 만들어 아래 12개 항목을 검증합니다.

- `main` 브랜치: `read(README.md)`는 허용되고, `write(blocked.py)`와 `edit(README.md)`는 `[vcs-guard]`로 차단되어 디스크 변경이 발생하지 않음
- `feature/demo` 브랜치: `write`/`edit`가 허용되며 `bad.py`(SyntaxError), `bad.json`(잘못된 JSON) 작성 시 `tool_result`에 `[FORMAT-GUARD:ERROR]` 피드백이 즉시 주입됨
- 정상 `good.py`(write + edit)와 `good.json`은 `[FORMAT-GUARD:OK]` 통과
- `02-audit-listener.ts`가 `pi.events`로 수신한 12건의 이벤트(`branch_blocked` 2, `branch_allowed` 5, `lint_error` 2, `lint_ok` 3)가 `PI_AUDIT_LOG` JSONL에 누락 없이 기록됨
