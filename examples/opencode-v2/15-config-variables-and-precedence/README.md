# V2-15: 설정 변수 치환(`{env:}`, `{file:}`), 계층 우선순위 및 `debug paths`

- **난이도**: ★★☆ · **모델**: 불필요(자동 검증은 `FakeLLM` 사용) · **기준**: opencode `v2.6.7`

## 무엇을 보여 주나

모노레포나 팀 환경에서는 전역 설정, 공용 팀 오버레이, 루트 설정, 하위 패키지 설정, 그리고 CI 인라인 오버레이가 한꺼번에 겹칩니다. 여기에 API 키나 내부 엔드포인트를 JSONC 파일에 하드코딩하지 않고 `{env:VAR}`·`{file:...}`로 안전하게 분리하는 패턴까지 함께 익혀야 운영 사고를 막을 수 있습니다.

이 예제는 실제 `opencode v2.6.7` 바이너리로 다음 4가지를 확인합니다.

1. **`{env:VAR}` 및 `{file:...}` 치환과 시크릿 마스킹**: `debug config`에서 일반 필드는 치환된 값으로 보이고 `apiKey`는 `***`로 마스킹되지만, 실제 LLM HTTP 요청에는 `{file:...}`의 원문 키가 전달됩니다.
2. **정확한 탐색·우선순위 계층**: 전역 설정 → `OPENCODE_CONFIG` → 직접 `opencode.jsonc`(root→cwd) → `.opencode/opencode.jsonc`(root→cwd) → `OPENCODE_CONFIG_CONTENT` 순서로 적용됩니다.
3. **충돌 해소(last-match-wins)**: 직접 `opencode.jsonc`의 `deny`를 `.opencode/opencode.jsonc`의 `allow`가 덮어쓰고, 다시 `OPENCODE_CONFIG_CONTENT`의 `deny`가 최우선으로 재차단하는 런타임 동작을 증명합니다.
4. **`opencode debug paths [name]`**: 전역 경로(`config`, `data`, `cache`, `state`, `db` 등)를 조회하는 방법과 `--standalone` 비호환 주의사항을 검증합니다.

## v1 대비 변화와 핵심 개념

### v2.6.7 설정 계층 우선순위 (아래로 갈수록 높은 우선순위)

| 순위 | 소스 | `debug config` `path` | 비고 |
| --- | --- | --- | --- |
| 1 (최하위) | 전역 `$XDG_CONFIG_HOME/opencode/opencode.jsonc` | 전역 config 경로 | 개인 기본값 |
| 2 | `OPENCODE_CONFIG=/path/to/overlay.jsonc` | 지정 파일 경로 | **주의**: 프로젝트 설정보다 **먼저** 로드됨 |
| 3 | 프로젝트 루트 → 하위 폴더의 직접 `opencode.jsonc` | 각 폴더의 `opencode.jsonc` | root→cwd 순서 |
| 4 | 프로젝트 루트 → 하위 폴더의 `.opencode/opencode.jsonc` | 각 폴더의 `.opencode/opencode.jsonc` | **모든** 직접 `opencode.jsonc`보다 나중에 로드 |
| 5 (최상위) | `OPENCODE_CONFIG_CONTENT='{"..."}'` | `path` 키 없음(인라인 문서) | CI·테스트·강제 정책 오버라이드용 최상위 계층 |

### 변수 치환 규칙

- **`{env:VAR}`**: 환경 변수 `VAR`의 값으로 치환됩니다. 미설정 변수는 오류로 중단하지 않고 빈 문자열 `""`로 치환됩니다.
- **`{file:./relative/path}`**: 해당 `opencode.jsonc` 파일이 위치한 디렉터리 기준 상대 경로 파일을 읽어 치환하며 끝 개행 문자(`\n`)를 자동으로 제거합니다. 존재하지 않는 파일도 `debug config`를 크래시시키지 않고 `""`로 처리됩니다.
- **시크릿 마스킹**: `provider.<id>.options.apiKey`에 `{file:...}`나 `{env:...}`를 쓰면 `opencode debug config` 출력에서는 `"***"`로 자동 가려집니다.

## 파일 구성

```text
15-config-variables-and-precedence/
├── README.md                                  이 문서
├── check.py                                   변수 치환·계층 순서·충돌 해소·debug paths 9항목 자동 검증
├── opencode.jsonc                             루트 직접 설정 ({env:}, {file:}, echo PRECEDENCE-CHECK deny)
├── .opencode/opencode.jsonc                   루트 .opencode 설정 (echo PRECEDENCE-CHECK allow로 역전)
├── packages/billing/
│   ├── opencode.jsonc                         하위 패키지 직접 설정
│   └── .opencode/opencode.jsonc               하위 패키지 .opencode 설정
├── team-overlay.jsonc                         OPENCODE_CONFIG 오버레이용 설정 파일
└── snippets/
    ├── demo-api-key.txt                       {file:...} API 키 치환 데모 파일 (가짜 키)
    └── operator-note.txt                      {file:...} 일반 문자열 치환 데모 파일
```

## 실행 방법

### 1. 자동 검증 실행 (권장, 모델 불필요)

```bash
cd examples/opencode-v2/15-config-variables-and-precedence
python3 check.py
```

### 2. CLI로 계층과 경로 직접 확인하기

```bash
cd examples/opencode-v2/15-config-variables-and-precedence

# 1) 전역 경로 조회 (--standalone을 붙이지 않는다!)
opencode debug paths
opencode debug paths config

# 2) 하위 패키지(packages/billing)에서 전체 설정 계층 및 치환 결과 확인
(cd packages/billing && \
  DEMO_API_BASE_URL=http://127.0.0.1:45678/v1 \
  OPENCODE_CONFIG="$PWD/../../team-overlay.jsonc" \
  OPENCODE_CONFIG_CONTENT='{"username":"inline-winner"}' \
    opencode --standalone debug config)
```

## 기대 결과

`python3 check.py` 실행 시 9개 검증이 모두 통과합니다.

```text
[PASS] 1) opencode debug paths(standalone=False)가 config/data/cache/state/db 경로 출력
[PASS] 2) opencode debug paths config가 격리 샌드박스의 config 경로만 정확히 출력
[PASS] 3) debug paths에 --standalone 전달 시 Unrecognized flag 오류로 실패(rc!=0)
[PASS] 4) {env:VAR}·{file:...} 치환 성공 및 debug config 내 apiKey 마스킹(***) 확인
[PASS] 5) 설정 탐색 순서: global < OPENCODE_CONFIG < 직접(root→cwd) < .opencode/(root→cwd) < CONFIG_CONTENT
[PASS] 6) debug agents에서 직접 opencode.jsonc(deny) 뒤에 .opencode/opencode.jsonc(allow)가 위치
[PASS] 7) 런타임 우선순위: .opencode/(allow)가 직접 설정(deny)을 이기고, CONFIG_CONTENT(deny)가 최우선으로 재차단
[PASS] 8) {file:./key.txt}로 주입한 apiKey가 실제 HTTP 요청 Authorization 헤더에 원문 전달됨
[PASS] 9) 미설정 {env:...}·존재하지 않는 {file:...}는 오류 종료 없이 빈 문자열('')로 치환
== 9 checks, 0 failed, 0 warnings
```

## 실전 함정 및 주의사항

1. **`opencode debug paths`에는 `--standalone`을 붙이면 안 됩니다**: `debug config`·`debug agents`와 달리 `debug paths`는 서버를 띄우지 않는 순수 로컬 명령이라 `--standalone` 플래그를 인식하지 못하고 `Unrecognized flag: --standalone` 오류로 종료합니다.
2. **`OPENCODE_CONFIG`가 프로젝트 설정을 덮어쓰지 않습니다**: `OPENCODE_CONFIG`는 전역 설정 직후, 프로젝트 설정 **이전**에 로드됩니다. 프로젝트 설정까지 강제로 덮어쓰는 최상위 오버레이가 필요할 때는 반드시 **`OPENCODE_CONFIG_CONTENT`**를 사용하세요.
3. **`.opencode/opencode.jsonc`가 모든 직접 `opencode.jsonc`보다 우선합니다**: 심지어 하위 폴더의 직접 `packages/billing/opencode.jsonc`보다도 루트의 `.opencode/opencode.jsonc`가 나중에 평가됩니다. 모노레포에서 규칙이 예상과 다르게 적용된다면 `opencode --standalone debug config` 배열 순서를 먼저 확인하세요.
4. **오타 난 `{env:...}`·`{file:...}`의 조용한 빈 문자열 치환**: 환경 변수 이름이나 파일 경로에 오타가 있어도 설정 로더가 크래시하지 않고 `""`로 치환합니다. 인증 실패가 나면 `debug config`로 `baseURL`이 비어 있지 않은지, 파일 경로가 `opencode.jsonc` 위치 기준 상대 경로인지 점검하세요.
