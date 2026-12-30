# OMP-17: 구조적 AST 검색(`ast_grep`)과 2단계 안전 리팩터링(`ast_edit` + `resolve`/`reject`)

- **난이도**: ★★☆ · **모델**: 불필요 (`FakeLLM`) · **기준**: `omp/19.8.11`

## 목적

정규식 검색·치환은 주석이나 문자열 리터럴까지 건드려 대규모 코드모드에서 치명적인 오탐을 냅니다. 이 예제는 OMP 내장 Tree-sitter 기반 구조 도구인 `ast_grep`과 `ast_edit`을 Python + TypeScript 다중 언어 픽스처에서 검증합니다.

1. **도구 활성화 제어**: `astGrep.enabled: true`(기본 `false`)와 `astEdit.enabled: true`(기본 `true`) 설정 및 비활성 시 fail-fast(exit code 2) 확인
2. **구조적 검색(`ast_grep`)**: 메타변수(`$USER`, `$AMT`, `$$$ARGS`)로 실제 함수 호출 노드만 캡처하고 주석(`#`, `//`, `/* */`)과 문자열 리터럴은 완벽히 제외
3. **2단계 스테이징 리팩터링(`ast_edit` → `resolve` / `reject`)**: `ast_edit`는 즉시 디스크를 수정하지 않고 diff 미리보기 proposal을 스테이징하며, `reject`로 안전 폐기하거나 `resolve`로 확정 적용
4. **0건 매칭 엣지 케이스**: 일치 노드가 없을 때 오류 대신 명확한 무변경 응답(`No matches found` / `No replacements made`) 확인

## 파일 구성

```text
17-ast-grep-and-ast-edit-refactoring/
├── .omp/
│   └── config.yml        # astGrep.enabled: true, astEdit.enabled: true
├── fixtures/
│   ├── billing.py        # 실제 legacy_charge() 2건 + 주석/문자열 미끼 포함 Python 픽스처
│   └── logger.ts         # 실제 console.log() 2건 + 한줄/블록 주석·문자열 미끼 포함 TS 픽스처
├── check.py              # 10개 격리 자동 검증 (임시 복사본에서만 수정, 원본 fixtures 보존)
└── README.md             # 이 문서
```

## 검증 명령

```bash
cd examples/omp/17-ast-grep-and-ast-edit-refactoring

# 1) 프로젝트 설정에서 astGrep / astEdit 활성화 상태 확인
omp config list --json --scope=project

# 2) 자동 검증 전체 실행 (sb.root 복사본에서 실행되므로 fixtures/는 변경되지 않음)
python3 check.py
```

## 핵심 포인트

### 1. 실제 도구 파라미터 스키마 (`omp/19.8.11` 실측)

| 도구 | 필수 파라미터 | 선택 파라미터 | 역할 |
|---|---|---|---|
| `ast_grep` | `pat` | `path`, `lang`, `skip` | 단일 AST 패턴 구조 검색 (`$NAME` 단일 노드, `$$$NAME` 가변 인자) |
| `ast_edit` | `ops: [{pat, out}]`, `paths: [...]` | — | AST 치환안 생성 후 **proposal 스테이징** (파일 미수정) |
| `resolve` | `reason` | — | 스테이징된 `ast_edit` 변경안을 디스크에 실제 반영 |
| `reject` | `reason` | — | 스테이징된 `ast_edit` 변경안을 폐기 (원본 100% 유지) |

### 2. 왜 2단계 `ast_edit` → `resolve`/`reject`인가?

- `ast_edit`를 호출하면 도구 결과에 `Staged as a proposal — files NOT modified yet.`와 라인 단위 diff가 먼저 반환됩니다.
- 모델(또는 승인 루프)이 diff를 검토한 뒤 의도치 않은 치환이 있으면 `reject`로 되돌리고, 정확하면 `resolve`로 한 번에 커밋합니다.
- 실제 코드모드 결과에서 Python의 `# legacy_charge(...)`, `"Do not call legacy_charge(...)"`, `def legacy_charge(...)` 선언은 모두 원형 그대로 유지되고 오직 실제 호출식 2곳만 `charge_v2(user=..., amount=...)`로 바뀝니다.

## 주의할 점

- **`astGrep.enabled`의 기본값은 `false`입니다**: `astEdit.enabled`는 기본 `true`이지만 `ast_grep`은 기본 비활성입니다. 설정에서 켜지 않은 채 `--tools read,ast_grep,ast_edit`를 넘기면 세션이 시작되지 않고 **종료 코드 `2`** (`Error: Built-in tools unavailable in this session: ast_grep`)로 즉시 종료됩니다.
- **`resolve` / `reject` 도구는 `ast_edit` 사용 시 자동 노출됩니다**: `--tools read,ast_grep,ast_edit`만 명시해도 스테이징 제어를 위해 `resolve`와 `reject` 스키마가 모델에 함께 전달됩니다.
- **`ast_edit` 파라미터 이름은 `ops` + `paths`(복수 배열)입니다**: `ast_grep`의 단수 `path`(문자열)와 달리 `ast_edit`는 `paths: ["..."]` 배열과 `ops: [{"pat": "...", "out": "..."}]` 배열을 받습니다.
- **`ast_grep` 캡처 메타변수는 알파벳순으로 정렬 출력됩니다 (`omp/19.8.11` 실측)**: 패턴에 `legacy_charge($USER, $AMT)`라고 써도 결과의 `meta:` 줄은 `AMT=1500, USER=primary_user`처럼 키 알파벳순으로 출력됩니다.
