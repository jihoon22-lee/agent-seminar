# PI-15: 설정 우선순위(전역 vs 프로젝트), `shellCommandPrefix`, `defaultTools` 및 시스템 프롬프트 조립

- **난이도**: ★★☆ · **모델**: 불필요(자동 검증은 `FakeLLM` 사용) · **기준**: pi `1.11.0`

## 목적

Pi는 전역 설정(`~/.pi/agent/`), 프로젝트 설정(`.pi/`), 그리고 CLI 플래그 세 계층이 겹쳐 동작합니다. 이때 **어떤 항목은 병합(combine/delta)되고, 어떤 항목은 덮어쓰기(replace)되는지**를 정확히 알지 못하면 도구 권한이나 셸 환경, 시스템 지침이 의도와 다르게 동작합니다.

이 예제는 실제 `pi 1.11.0` 바이너리로 다음 4가지 계층 규칙을 끝까지 검증합니다.

1. **`defaultTools` 3단 우선순위**: Pi 기본 4도구(`read`, `bash`, `edit`, `write`) → 전역 `settings.json` 델타(`+grep`, `-write`) → 프로젝트 `.pi/settings.json` 델타(`+find`, `+ls`) 또는 평문 전체 교체 → CLI `--tools`(델타/allowlist) 및 `--exclude-tools`
2. **`shellCommandPrefix` 스칼라 덮어쓰기 & 비대화형 셸 초기화**: 모든 `bash` 도구 호출 직전에 환경 변수 주입 및 `shopt -s expand_aliases` 별칭 활성화 수행(프로젝트 설정이 전역을 결합하지 않고 대체)
3. **시스템 프롬프트 조립 규칙**:
   - `AGENTS.md`: 전역(`<agent-dir>/AGENTS.md`) + 프로젝트(`AGENTS.md`)가 **모두 결합**되며, 같은 폴더의 `AGENTS.override.md`는 그 폴더의 `AGENTS.md`만 대체
   - `APPEND_SYSTEM.md`: 신뢰된 프로젝트 `.pi/APPEND_SYSTEM.md`가 있으면 전역 `<agent-dir>/APPEND_SYSTEM.md`를 **결합하지 않고 대체**
   - `--append-system-prompt`: 파일 경로·인라인 텍스트를 **복수 회** 지정해 결합하며, 지정 시 `APPEND_SYSTEM.md`(전역·프로젝트) 전체를 최우선 대체함
   - `--no-context-files` (`-nc`): 전역·프로젝트 `AGENTS.md` 탐색만 끄고 `APPEND_SYSTEM.md`는 유지
4. **Project Trust(`--approve` vs `--no-approve`) 반영**: 비승인 시 프로젝트 `settings.json`과 `.pi/APPEND_SYSTEM.md`는 무시되어 전역 설정으로 폴백하지만, 컨텍스트 파일(`AGENTS.md`)은 신뢰 여부와 무관하게 계속 로드됨

## 파일 구성

```text
15-settings-precedence-and-shell/
├── README.md                  이 문서
├── check.py                   전역/프로젝트 우선순위·shellCommandPrefix·도구·시스템 프롬프트 11항목 자동 검증
├── AGENTS.md                  프로젝트 컨텍스트 지침 ([PROJECT-AGENTS-PI15])
├── extra-policy.md            --append-system-prompt 파일 전달용 ([CLI-APPEND-FILE-PI15])
└── .pi/
    ├── settings.json          defaultTools(["+find", "+ls"]) + shellCommandPrefix(env & alias)
    └── APPEND_SYSTEM.md       프로젝트 시스템 추가 지침 ([PROJECT-APPEND-SYSTEM-PI15])
```

## 검증 명령

### 1. 자동 검증 실행 (권장, 모델 불필요)

```bash
python3 examples/pi/15-settings-precedence-and-shell/check.py
# 또는 통합 러너:
python3 tools/run_checks.py 15-settings-precedence-and-shell
```

### 2. CLI로 직접 조합 체험하기

```bash
cd examples/pi/15-settings-precedence-and-shell

# 프로젝트 설정 승인 + 추가 정책 파일 + 인라인 프롬프트 + 읽기 전용 1회 오버라이드
pi --approve \
  --tools read,grep,find,ls \
  --append-system-prompt ./extra-policy.md \
  --append-system-prompt "모든 답변은 3줄 이내로 작성" \
  -p "현재 폴더 구성을 요약해줘"
```

## 핵심 포인트

### 설정 항목별 전역 vs 프로젝트 병합 규칙

| 항목 | 전역 + 프로젝트 동작 | `--no-approve` 시 | CLI 최상위 오버라이드 |
|---|---|---|---|
| `defaultTools` (`+`/`-`만 포함) | **델타 누적 병합** (기본 → 전역 → 프로젝트) | 전역만 적용 | `--tools +a,-b` (델타) / `--tools a,b` (전체 교체) / `--exclude-tools` |
| `defaultTools` (평문 이름 포함) | 프로젝트 배열이 전역을 **완전 교체** | 전역만 적용 | 동일 |
| `shellCommandPrefix` | 프로젝트 문자열이 전역을 **완전 교체** | 전역만 적용 | 없음 |
| `AGENTS.md` | 전역 + 상위 폴더 + 작업 폴더 **모두 결합** | **여전히 로드됨** | `--no-context-files` (`-nc`)로 비활성화 |
| `AGENTS.override.md` | **같은 폴더**의 `AGENTS.md`만 대체(전역 유지) | **여전히 로드됨** | `--no-context-files` (`-nc`) |
| `APPEND_SYSTEM.md` | 프로젝트 `.pi/APPEND_SYSTEM.md`가 전역을 **대체** | 전역으로 폴백 | `--append-system-prompt` (복수 지정 시 서로 결합하되 `APPEND_SYSTEM.md`를 **대체**) |

### 기대 결과 (`check.py` 11항목)

- 전역 `["+grep", "-write"]` + 프로젝트 `["+find", "+ls"]`가 정확히 6개 도구(`bash`, `edit`, `find`, `grep`, `ls`, `read`)로 계산됩니다.
- `bash` 도구 실행 시 `SCOPE=project`, `PROJ=from-project`, `GLOBAL=none`, `ALIAS-OK-PI15`가 출력되어 `shellCommandPrefix`의 교체 동작과 별칭 확장을 증명합니다.
- `--no-approve`에서는 `SCOPE=global`, `GLOBAL=from-global`, `[GLOBAL-APPEND-SYSTEM-PI15]`로 폴백하되 `[PROJECT-AGENTS-PI15]`는 유지됩니다.
- `--tools +write,-bash`, `--tools read,grep`, `--exclude-tools bash,edit`, `--append-system-prompt` 복수 지정, `--no-context-files`, `AGENTS.override.md`가 모두 의도대로 검증됩니다.

## 주의할 점

1. **`shellCommandPrefix`는 매 `bash` 호출마다 새로 실행됩니다**: Pi는 매 명령마다 비대화형 셸(`bash -c`)을 새로 띄우고 prefix 뒤에 개행(`\n`)으로 명령을 이어 붙입니다. 대화형 프롬프트나 무거운 초기화(`.zshrc` source 등)를 넣으면 모든 `bash` 호출이 느려지거나 멈출 수 있습니다.
2. **`shellCommandPrefix`는 확장 도구가 아닌 기본 `bash` 도구에만 적용됩니다**: 확장이 `bash` 도구를 대체하거나 자체 실행기를 구현한 경우에는 별도 환경 주입이 필요합니다.
3. **`APPEND_SYSTEM.md`는 결합되지 않고 교체되며, `--append-system-prompt`는 파일까지 대체합니다**: 우선순위는 `CLI --append-system-prompt(복수 결합)` > `.pi/APPEND_SYSTEM.md` > `<agent-dir>/APPEND_SYSTEM.md`입니다. 프로젝트 지침을 유지하면서 추가 문구를 덧붙이려면 `AGENTS.md`를 함께 쓰거나 `--append-system-prompt .pi/APPEND_SYSTEM.md --append-system-prompt ...`처럼 명시적으로 함께 넘기세요.
4. **`--tools`에 평문 이름과 `+`/`-`를 섞어 쓸 수 없습니다**: `read,+grep` 형태는 허용되지 않으며, 전체 교체(`read,grep`) 또는 순수 델타(`+grep,-write`) 중 한 가지만 사용해야 합니다.
