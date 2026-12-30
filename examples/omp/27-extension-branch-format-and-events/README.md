# OMP-27: 두 확장 간 `pi.events` 버스 — 보호 브랜치 가드, Python/JSON 문법 검증, 재귀 시크릿 마스킹 & `stream.redactPatterns`

- **난이도**: ★★☆ · **모델**: 불필요 (`FakeLLM` 자동 검증) · **기준**: `omp/19.8.11`

## 목적

보안 가드·문법 검증·시크릿 마스킹과 감사 로그 기록을 **서로 다른 두 확장 파일**로 분리해 `pi.events` 공유 이벤트 버스로 연결하고, `omp` 내장 `stream.redactPatterns` 설정과 함께 다층 방어(Defense-in-Depth)를 구성하는 실전 패턴을 검증합니다.

1. **`.omp/extensions/01-branch-and-format.ts`** (정책 집행 · 검증 · 마스킹 · 이벤트 발행):
   - **`tool_call` 브랜치 가드**: `pi.exec("git", ["rev-parse", "--abbrev-ref", "HEAD"])`로 현재 브랜치를 조회해 `main`/`master`(`OMP_PROTECTED_BRANCHES`로 커스터마이징 가능)에서 `write`와 `edit`을 차단합니다. (`read`는 허용)
   - **`omp/19.8.11` 전용 `edit` 패치 파서**: `omp`의 `edit` 도구는 `{ path, oldText, newText }` 대신 `@@:open <path>` 패치 문자열(`input.input`)을 사용합니다. `write`의 `input.path`와 `edit`의 `@@:open` 헤더를 모두 파싱해 대상 파일 목록을 정확히 추출합니다.
   - **`tool_result` Python/JSON 문법 검증**: 허용 브랜치(`feature/*`)에서 `.py` 파일은 `python3 -B -c "import ast..."`(`__pycache__` 생성 차단)로, `.json` 파일은 `JSON.parse`로 검사해 `[FORMAT-GUARD:OK]` 또는 `[FORMAT-GUARD:ERROR]` 피드백을 모델이 받는 도구 결과에 덧붙입니다.
   - **`tool_result` 재귀 시크릿 마스킹**: `content` 텍스트 블록뿐 아니라 중첩 객체·배열을 포함한 `details` 전체를 재귀 순회하여 `sk-live-...`, `ghp_...`, `AKIA...`, `Bearer ...`, `OMP_INTERNAL_TOKEN_...`을 `[REDACTED:...]`로 치환합니다.
2. **`.omp/extensions/02-audit-listener.ts`** (느슨하게 결합된 감사 로그 구독자):
   - 정책 로직을 전혀 알지 못한 채 `pi.events.on("guard:event", ...)`만 구독해 `OMP_AUDIT_LOG` 경로에 순번(`seq`)과 타임스탬프(`ts`)가 붙은 JSONL 감사 로그를 기록합니다.
3. **`.omp/config.yml` (`stream.redactPatterns`)**:
   - 실시간 스트리밍(`omp stream`) 계층에서도 동일한 사내 토큰·키 정규식이 마스킹되도록 프로젝트 설정을 선언하고 `omp config list --json`으로 반영을 검증합니다.

## 확장 간 이벤트 아키텍처

```text
[LLM tool call: read / write / edit]
        │
        ▼
01-branch-and-format.ts
  ├─ tool_call  ──► pi.exec("git", ["rev-parse", "--abbrev-ref", "HEAD"])
  │                  ├─ main/master ──► { block: true } + emit("guard:event", branch_blocked)
  │                  └─ feature/*   ──► 허용            + emit("guard:event", branch_allowed)
  └─ tool_result ─► 재귀 시크릿 마스킹 (content + details) ─► emit("guard:event", secret_redacted)
                  └► .py (python3 -B ast.parse) / .json (JSON.parse)
                     ├─ 오류 ──► [FORMAT-GUARD:ERROR] + emit("guard:event", lint_error)
                     └─ 정상 ──► [FORMAT-GUARD:OK]    + emit("guard:event", lint_ok)
                                                                 │
                                                pi.events 버스 ──┘
                                                                 ▼
                                                   02-audit-listener.ts
                                                     └─► OMP_AUDIT_LOG (JSONL)
```

## 파일 구성

```text
27-extension-branch-format-and-events/
├── README.md
├── check.py                                  # 격리 임시 Git 저장소 기반 11개 검증
└── .omp/
    ├── config.yml                            # stream.redactPatterns 프로젝트 설정
    └── extensions/
        ├── 01-branch-and-format.ts           # 브랜치 가드 + ast.parse/JSON.parse + 재귀 마스킹
        └── 02-audit-listener.ts              # pi.events("guard:event") 구독 + JSONL 감사 로그
```

## 실행 방법

```bash
cd examples/omp/27-extension-branch-format-and-events
python3 check.py
```

실제 프로젝트에서 사용하려면:

```bash
OMP_AUDIT_LOG=/tmp/omp-vcs-audit.jsonl omp
```

## `omp/19.8.11` 주의사항

- `omp`의 내장 `edit` 도구 입력 스키마는 `{ input: "@@:open <path>\n@@:find\n...\n@@:rep\n..." }`입니다. `event.input.path`만 검사하면 `edit` 호출의 대상 파일 검증을 놓치게 되므로 반드시 `@@:open` 헤더를 함께 파싱해야 합니다.
- `python3 -B` 플래그로 `ast.parse`를 실행해야 대상 저장소에 `__pycache__` 디렉터리가 남지 않습니다.
