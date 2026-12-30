# PI-19: 고급 프롬프트 템플릿(중첩 폴더·슬라이스), `@file` 첨부 및 커스텀 CLI 플래그(`registerFlag`)

- **난이도**: ★★☆ · **모델**: 불필요(자동 검증은 `FakeLLM` 사용) · **기준**: pi `1.11.0`

## 목적

팀이 자주 쓰는 프롬프트를 체계화하고 자동화 스크립트와 연동하려면 기본 `/review` 수준을 넘어 다음 4가지를 함께 알아야 합니다.

1. **고급 프롬프트 템플릿 치환**: 기본값(`${1:-default}`), 따옴표·이스케이프 인자(`"payment \"v2\" api"`), 범위 슬라이스(`${@:2:2}`), 나머지 인자(`${@:3}`), 전체 인자(`${@:-none}`)
2. **중첩 하위 폴더 탐색 규칙과 선택 로드**: 기본 `.pi/prompts/`는 **직계 `.md` 파일만** 스캔하므로 하위 폴더(`.pi/prompts/security/incident.md`)는 `.pi/settings.json`의 `"prompts": ["prompts/security"]` 또는 `--prompt-template <경로>`로 명시해야 로드됨
3. **CLI `@file` 첨부 주입**: `@attachments/spec.md @attachments/metrics.json`처럼 여러 파일을 `<file name="...">...</file>` 블록으로 첫 사용자 메시지에 자동 주입
4. **확장 커스텀 CLI 플래그 (`pi.registerFlag` / `pi.getFlag`)**: 확장 코드에서 `--profile`, `--strict-audit` 같은 팀 전용 CLI 옵션을 등록해 `pi --help`에 노출하고 `before_agent_start` 등에서 런타임 동작을 분기

## 파일 구성

```text
19-prompt-templates-and-at-files/
├── README.md                                  이 문서
├── check.py                                   템플릿 치환·중첩폴더·@file·registerFlag 함정까지 10항목 자동 검증
├── attachments/
│   ├── spec.md                                @file 첨부용 마크다운 명세 ([SPEC-ATTACHMENT-PI19])
│   └── metrics.json                           @file 복수 첨부용 JSON 메트릭 (METRICS-ATTACHMENT-PI19)
├── extra-prompts/
│   └── hotfix.md                              --no-prompt-templates + --prompt-template 명시 로드용 (/hotfix)
└── .pi/
    ├── settings.json                          "prompts": ["prompts/security"] — 중첩 폴더 템플릿 활성화
    ├── extensions/
    │   └── custom-flags.ts                    pi.registerFlag("profile", "strict-audit") + before_agent_start 주입
    └── prompts/
        ├── release-check.md                   직계 템플릿 (/release-check: $1, ${1:-...}, ${@:2:2}, ${@:3}, $@)
        └── security/
            └── incident.md                    하위 폴더 템플릿 (/incident: settings.prompts로 활성화)
```

## 검증 명령

### 1. 자동 검증 실행 (권장, 모델 불필요)

```bash
python3 examples/pi/19-prompt-templates-and-at-files/check.py
# 또는 통합 러너:
python3 tools/run_checks.py 19-prompt-templates-and-at-files
```

### 2. CLI로 직접 조합 체험하기

```bash
cd examples/pi/19-prompt-templates-and-at-files

# 1) 확장이 등록한 커스텀 플래그가 --help에 자동 반영되는지 확인
pi --approve --help | grep -E "profile|strict-audit"

# 2) 복수 @file 첨부 + 커스텀 플래그(boolean 뒤에는 -- 또는 =true 사용!)
pi --approve --profile release --strict-audit -- \
  @attachments/spec.md @attachments/metrics.json \
  "명세 변경이 p99 지연에 미칠 영향을 검토해줘"

# 3) 기본 템플릿 끄고 외부 핫픽스 템플릿 1개만 로드
pi --approve --no-prompt-templates --prompt-template ./extra-prompts/hotfix.md \
  -p "/hotfix INC-404 결제 타임아웃 패치"
```

## 핵심 포인트

### 프롬프트 템플릿 치환 문법 요약

| 문법 | 동작 | 예시 입력 `/release-check "payment \"v2\" api" prod latency security rollback` |
|---|---|---|
| `$1`, `${1:-core-api}` | 1번 인자(없으면 기본값), 따옴표·`\"` 해제 | `payment "v2" api` |
| `${2:-staging}` | 2번 인자(없으면 기본값) | `prod` |
| `${@:2:2}` | 2번부터 정확히 2개 인자 | `prod latency` |
| `${@:3}` | 3번부터 끝까지 | `latency security rollback` |
| `$@`, `${@:-none}` | 전체 인자(없으면 기본값) | 전체 결합 문자열 |

### 템플릿 탐색 & 격리 규칙

- **직계 파일 전용**: `.pi/prompts/*.md`만 자동 탐색되며 `.pi/prompts/security/incident.md` 같은 하위 디렉터리는 무시됩니다.
- **하위 디렉터리 활성화**: `.pi/settings.json`에 `"prompts": ["prompts/security"]`를 넣거나 `--prompt-template .pi/prompts/security`를 주면 로드되며, 명령 이름은 폴더 접두어 없이 파일명 기준 **`/incident`**가 됩니다.
- **`--no-prompt-templates` (`-np`)**: 자동/설정 탐색 템플릿을 모두 끄지만, 명시적 `--prompt-template <path>`는 예외적으로 로드됩니다.

## 주의할 점 (`pi 1.11.0` 실측 함정)

1. **boolean 커스텀 플래그 바로 뒤에 프롬프트를 놓지 마세요 (`--` 또는 `=true` 필수)**:
   - Pi는 확장을 로드하기 **전에** 1차 CLI 인자 파싱을 수행하므로, 확장이 등록한 `--strict-audit`이 boolean인지 string인지 미리 알지 못합니다.
   - `pi --approve --strict-audit "프롬프트"`처럼 쓰면 `"프롬프트"`가 `--strict-audit`의 값으로 소비되어 프롬프트가 비어 버리고(LLM 요청 0건) 종료됩니다.
   - **해결**: `pi --approve --strict-audit -- "프롬프트"`, `pi --approve --strict-audit=true "프롬프트"`, 또는 `--strict-audit --profile release "프롬프트"`처럼 boolean 플래그 뒤에 `--`, `=true`, 또는 다른 옵션을 배치하세요.
2. **`@file`과 `/템플릿`을 첫 프롬프트에 동시에 섞으면 템플릿이 확장되지 않습니다**:
   - Pi는 `@file`을 `<file name="...">...</file>\n` 형태로 첫 사용자 메시지의 **앞쪽**에 덧붙입니다. 따라서 메시지가 `/`로 시작하지 않게 되어 `/release-check` 확장이 트리거되지 않습니다.
   - `@file`과 템플릿을 함께 써야 한다면 템플릿 인자로 파일 경로를 넘겨 `read` 도구로 읽게 하거나, `@file`에는 일반 자연어 지시를 결합하세요.
3. **팩토리 함수 내부에서 `pi.getFlag()`를 읽지 마세요**:
   - 확장 팩토리 실행 시점은 CLI 플래그 값 바인딩 이전이므로 `pi.getFlag()`는 항상 `default` 값만 반환합니다(`check.py` 9번의 `factory_seen=standard`). 반드시 `session_start`, `before_agent_start` 등 로딩 이후 이벤트에서 조회하세요.
4. **RPC 모드에서는 `@file`이 거부됩니다**: `--mode rpc`에서는 `@file` 인자를 사용할 수 없으며 JSONL 명령으로 입력을 전달해야 합니다.
