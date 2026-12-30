# OMP-18: 상태 유지형 `eval` 커널(Python + Bun JS) & `omp read` CLI 검사

- **난이도**: ★★☆ · **모델**: 불필요 (`FakeLLM` + CLI) · **기준**: `omp/19.8.11`

## 목적

OMP의 시그니처 기능인 **듀얼 런타임 상태 유지형 `eval` 도구**(`language: "py"` Python 서브프로세스 커널 + `language: "js"` Bun 런타임)와 CLI 파일·디렉터리 검사기 `omp read`를 함께 검증합니다.

1. **Python 커널 영속성**: Turn 1에서 정의한 최상위 변수(`totals`)와 헬퍼 함수(`record_sample`)가 Turn 2에서도 그대로 유지·갱신됨
2. **Bun JS 커널 영속성**: Turn 1에서 `await Bun.file("orders.json").json()`으로 집계한 `globalThis.jsLedger` 상태가 Turn 2에서도 유지·갱신됨
3. **셀 예외 격리 및 복구**: Python `ZeroDivisionError`나 JS `throw new Error(...)`가 `[exit code 1]`을 반환해도 커널이 죽지 않고 다음 턴에서 이전 상태를 계속 사용 가능
4. **언어별 선택적 `reset: true`**: `language: "py", reset: true` 실행 시 Python 네임스페이스만 초기화되고 Bun JS 커널 상태는 손상 없이 유지됨
5. **`omp read` CLI 검사**: 파일 전체, 라인 범위(`:10-12`), JSON jq 쿼리(`?q=...`), 디렉터리 목록 출력 확인

## 파일 구성

```text
18-eval-stateful-py-js-cells/
├── .omp/
│   └── config.yml        # eval.py: true, eval.js: true, browser.enabled: false
├── fixtures/
│   ├── orders.json       # Bun.file() 집계 및 omp read ?q= jq 쿼리용 주문 데이터
│   └── metrics.csv       # Python CSV 분석 및 omp read :10-12 슬라이스용 25행 지표 파일
├── check.py              # 11개 격리 자동 검증 스크립트
└── README.md             # 이 문서
```

## 검증 명령

```bash
cd examples/omp/18-eval-stateful-py-js-cells

# 1) omp read CLI로 파일, 라인 범위, JSON jq 쿼리, 디렉터리 직접 확인
omp read fixtures/orders.json
omp read 'fixtures/orders.json?q=[.[] | select(.status=="paid") | .customer]'
omp read fixtures/metrics.csv:10-12
omp read fixtures

# 2) 자동 검증 전체 실행 (호스트 ~/.omp 미변경)
python3 check.py
```

## 핵심 포인트

### 1. Python 커널 vs Bun JS 커널 동작 비교

| 항목 | `language: "py"` | `language: "js"` |
|---|---|---|
| 실행 런타임 | 지속형 일반 Python 서브프로세스 (IPython 아님) | 인프로세스 Bun 런타임 (`Bun.file`, `Bun.write`, `Bun.$` 지원) |
| 상태 영속 범위 | 최상위 변수·함수·import가 세션 턴 및 컴팩션 넘어 유지 | `var` / `globalThis.*`가 세션 턴 넘어 유지 |
| 예외 발생 시 | Traceback + `[exit code 1]` 반환, **이전 상태 생존** | Error 스택 + `[exit code 1]` 반환, **이전 상태 생존** |
| `reset: true` | **Python 커널만** 초기화 (JS 커널 무영향) | **JS 커널만** 초기화 (Python 커널 무영향) |

### 2. `omp read` 인라인 셀렉터

- `omp read path/to/file.csv:10-12` — 파일의 지정 라인 구간을 컨텍스트와 함께 조회 (마지막에 `[Showing lines ... Use :<next>- to continue]` 안내 포함)
- `omp read 'path/to/data.json?q=.[] | select(.status=="paid")'` — 내장 jq 필터로 JSON에서 필요한 필드만 즉시 추출
- `omp read path/to/dir` — 디렉터리 내 파일 목록과 크기, 수정 시각 요약 출력

## 주의할 점

- **Python 커널은 IPython이 아닌 일반 Python 서브프로세스입니다 (`omp/19.8.11` 실측)**: `omp config list` 설명 문구에는 "IPython kernel"이라고 남아 있지만, 실제 `eval` 도구 스키마와 런타임은 일반 Python 서브프로세스이므로 `get_ipython()`, `obj?`, `%matplotlib`는 지원하지 않습니다(`%pip`, `%time`, `!cmd` 등 일부 매직만 Python으로 변환).
- **JS 셀 간 상태 공유에는 `globalThis` 또는 `var`를 사용하세요**: `const`/`let` 최상위 선언은 셀 재실행 시 재선언 충돌을 일으킬 수 있으므로, 여러 턴에 걸쳐 변이할 공유 상태는 `globalThis.myState`나 `var`로 보관하는 것이 안전합니다.
- **`omp read <file>:10-12`의 최소 윈도우 패딩**: 짧은 구간을 요청하면 OMP의 `read` 렌더러가 앞뒤 컨텍스트 라인을 약간 덧붙여 보여 줍니다(예: 25행 파일에 `:10-12` 요청 시 9~15행 표시).
