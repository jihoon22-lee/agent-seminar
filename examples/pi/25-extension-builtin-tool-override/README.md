# PI-25: 내장 도구 오버라이드 (`read` 경로 감옥 · 출력 절단 · 감사 헤더) & `--no-builtin-tools` / `--no-tools`

- **난이도**: ★★☆ · **모델**: 불필요 (`FakeLLM` 자동 검증) · **기준**: `pi 1.11.0`

## 목적

Pi 확장(Extension)은 `pi.registerTool({ name: "read", ... })`처럼 **내장 도구와 같은 이름**으로 도구를 등록해 기본 구현을 경고 없이 교체할 수 있습니다. 이 예제는 실무 보안/관측 요구사항을 반영해 내장 `read` 도구를 다음 3가지 기능으로 강화하고, 도구 노출 제어 플래그(`--no-builtin-tools` vs `--no-tools`)의 정확한 차이를 검증합니다.

1. **워크스페이스 경로 감옥(Path-Jail)**: `../` 상대 경로 탈출, 워크스페이스 밖 절대 경로, 심볼릭 링크(`realpathSync`) 탈출을 모두 차단합니다.
2. **자동 줄/바이트 상한 절단(Output Truncation)**: Pi 공식 유틸리티 `truncateHead()`와 `formatSize()`로 출력 상한(기본 40줄 / 4KB, `PI_READ_MAX_LINES`/`PI_READ_MAX_BYTES`로 조정 가능)을 적용하고, 다음 페이지네이션 `offset`/`limit` 안내를 붙입니다.
3. **감사 헤더 주입(Audit Header)**: 모든 성공 읽기 결과 상단에 `[AUDIT-READ path=... lines=... bytes=... truncated=...]` 메타 헤더를 주입하고, 선택적으로 `PI_READ_AUDIT_LOG` JSONL 파일에 허용/차단 이력을 남깁니다.

## 핵심 개념 및 `pi 1.11.0` 동작 규칙

### 1. 내장 도구 오버라이드 시 상속되는 것 vs 상속되지 않는 것

| 항목 | 동작 |
|---|---|
| `renderCall` / `renderResult` | **슬롯별 자동 상속** — 생략하면 내장 `read`의 TUI 구문 강조 렌더러를 그대로 사용 |
| `promptSnippet` / `promptGuidelines` | **상속되지 않음** — 오버라이드 정의에 명시해야 시스템 프롬프트(`<tools>`, `<rules>`)에 유지됨 |
| `details` 구조 | TUI/세션 로직과 호환되도록 `truncation?: TruncationResult` 등 호환 형식을 유지 |

### 2. `--no-builtin-tools` vs `--no-tools` 차이 (`pi 1.11.0`)

`pi 1.11.0`에서는 두 플래그가 명확히 분리되어 있습니다.

| 플래그 | 내장 도구 (`bash`, `edit`, `write` 등) | 확장 등록 도구 (`read` 오버라이드, `workspace_info`) | 용도 |
|---|---|---|---|
| 기본값 | 활성 (`read`, `bash`, `edit`, `write`) | 활성 | 일반 코딩 워크플로 |
| `--no-builtin-tools` (`-nbt`) | **비활성** | **활성 유지** | 확장이 제공한 안전한 도구 세트만 LLM에 노출 |
| `--no-tools` (`-nt`) | **비활성** | **비활성** (도구 0개) | 순수 텍스트 대화·요약 전용 실행 |

## 파일 구성

```
25-extension-builtin-tool-override/
├── README.md
├── check.py                              # 경로 감옥·절단·페이지네이션·플래그 13개 항목 검증
├── .pi/
│   └── extensions/
│       └── jailed-read.ts                # read 오버라이드 + workspace_info 커스텀 도구
└── fixtures/
    ├── notes.txt                         # 정상 읽기용 소형 파일
    └── large-log.txt                     # 120줄(약 10KB) 절단 및 페이지네이션 테스트 파일
```

## 실행 방법

```bash
cd examples/pi/25-extension-builtin-tool-override

# 자동 검증 실행 (임시 샌드박스에서 경로 탈출·심볼릭 링크·절단·플래그 모두 확인)
python3 check.py

# 대화형으로 확장 도구만 노출해 실행해 보기
pi --approve --no-builtin-tools
```

## 기대 결과

`python3 check.py` 실행 시 아래 핵심 항목들이 모두 `[PASS]`로 통과합니다.

- 모델에 선언된 `read` 도구의 설명과 시스템 프롬프트(`promptSnippet`, `promptGuidelines`)가 오버라이드 버전으로 교체됨
- `fixtures/notes.txt` 읽기 시 `[AUDIT-READ path=fixtures/notes.txt ... truncated=false]` 헤더가 포함됨
- `../outside-secret.txt`, 워크스페이스 밖 절대 경로, 워크스페이스 밖을 가리키는 심볼릭 링크가 모두 `[read-jail]` 오류로 차단되며 원본 비밀 문자열이 LLM 요청 어디에도 노출되지 않음
- `fixtures/large-log.txt`(120줄) 읽기 시 `truncateHead`로 절단되고 `[Output truncated: ...]` 안내가 추가되며, `offset=115, limit=10` 호출로 마지막 줄(`END-MARKER-LINE-120`)까지 조회 가능
- `--no-builtin-tools`에서는 `["read", "workspace_info"]`만 모델에 전달되고, `--no-tools`에서는 도구 목록 자체가 비워짐
- `--no-approve` 실행 시 프로젝트 확장이 로드되지 않아 내장 `read`가 감사 헤더 없이 동작함
