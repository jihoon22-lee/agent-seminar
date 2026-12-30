# OMP-15: 설정 계층(`config.yml`), 반복 `--config` 오버레이, `--add-dir` 워크스페이스, 프로필 격리

- **난이도**: ★★☆ · **모델**: 불필요 (`FakeLLM` + CLI) · **기준**: `omp/19.8.11`

## 목적

OMP의 설정·컨텍스트·워크스페이스 격리 체계를 한 번에 정리하고 자동 검증합니다.

1. **4단 설정 계층**: 전역(`$PI_CODING_AGENT_DIR/config.yml`) < 프로젝트(`<cwd>/.omp/config.yml`) < CLI `--config overlay1.yml` < CLI `--config overlay2.yml`
2. **CLI 설정 관리**: `omp config list --json --scope=global|project`, `omp config get` (`--json`, `--config`), `omp config set` / `omp config reset`
3. **컨텍스트 파일 제어**: `AGENTS.md` + `contextFiles.extra`(`AGENTS.local.md`) 자동 주입 vs `--no-context-files` 일괄 차단
4. **멀티 워크스페이스**: 반복 `--add-dir <dir>`로 현재 작업 디렉터리 밖의 공유 문서·스키마 디렉터리를 `<workspace-roots>`에 노출
5. **완전 격리**: `PI_CODING_AGENT_DIR` vs `--profile` / `OMP_PROFILE`의 우선순위 및 저장 경로 차이

## 파일 구성

```text
15-config-overlays-and-workspaces/
├── .omp/
│   └── config.yml        # 프로젝트 설정 층 (tui.motion=reduced, grep.contextAfter=2, contextFiles.extra)
├── AGENTS.md             # 프로젝트 기본 컨텍스트 지침
├── AGENTS.local.md       # contextFiles.extra로 추가 로드되는 로컬 지침
├── overlay-ci.yml        # 1차 CLI 오버레이 (motion=none, tight=true, contextBefore=3)
├── overlay-debug.yml     # 2차 CLI 오버레이 (motion=full, titlePrefix="[debug] ")
├── check.py              # 12개 격리 자동 검증 스크립트
└── README.md             # 이 문서
```

## 검증 명령

```bash
cd examples/omp/15-config-overlays-and-workspaces

# 1) 레이어별 스코프 확인
omp config list --json --scope=project
omp config list --json --config overlay-ci.yml --config overlay-debug.yml

# 2) 단건 조회 + 오버레이 적용
omp config get tui.motion --json
omp config get tui.titlePrefix --config overlay-debug.yml

# 3) 컨텍스트 파일 주입 vs 제외 비교
omp render-system | grep -E "OMP15_(PROJECT|EXTRA)_POLICY"
omp render-system --no-context-files | grep -E "OMP15_(PROJECT|EXTRA)_POLICY" || echo "excluded"

# 4) 자동 검증 전체 실행 (호스트 ~/.omp 미변경)
python3 check.py
```

## 핵심 포인트

### 1. 설정 계층 우선순위 (낮음 → 높음)

| 순위 | 레이어 | 경로 / 플래그 | 비고 |
|---|---|---|---|
| 1 | 기본값 | OMP 내장 스키마 | `omp config reset <key>` 시 복귀 |
| 2 | 전역 | `$PI_CODING_AGENT_DIR/config.yml` (기본 `~/.omp/agent/config.yml`) | `--scope=global`로만 조회 가능 |
| 3 | 프로젝트 | `<cwd>/.omp/config.yml` | `--scope=project`로만 조회 가능 |
| 4 | 1차 오버레이 | `--config overlay-ci.yml` | 비충돌 키는 하위 층과 병합 |
| 5 | 2차 오버레이 | `--config overlay-debug.yml` | 반복 `--config`는 **뒤쪽 인자가 승리** |

### 2. 멀티 워크스페이스(`--add-dir`)와 컨텍스트 파일

- `--add-dir /path/a --add-dir /path/b`를 넘기면 에이전트 시스템 프롬프트의 `<workspace-roots>` 블록에 모든 추가 루트가 등록되어, 모델이 절대 경로로 `read`할 수 있습니다.
- `contextFiles.extra: ["AGENTS.local.md"]`는 파일명 배열(경로 아님)을 지정해 `AGENTS.md`와 함께 주입하며, `--no-context-files` 한 번으로 기본·추가 컨텍스트 파일을 모두 끌 수 있습니다.

### 3. `PI_CODING_AGENT_DIR` vs `--profile` / `OMP_PROFILE`

- 일반 격리/테스트에서는 `PI_CODING_AGENT_DIR=/tmp/.../agent`로 설정·세션·모델 경로를 통째로 바꿉니다.
- `--profile <name>` 또는 `OMP_PROFILE=<name>`을 지정하면 `$HOME/.omp/profiles/<name>/agent`를 사용합니다.

## 주의할 점

- **`--profile`은 `PI_CODING_AGENT_DIR`보다 우선합니다 (`omp/19.8.11` 실측)**: 두 설정이 동시에 있으면 `PI_CODING_AGENT_DIR`를 무시하고 `$HOME/.omp/profiles/<name>/agent`를 가리킵니다. 테스트에서 `--profile`을 검증할 때는 반드시 임시 `HOME`을 함께 격리해야 호스트 `~/.omp/profiles`를 오염시키지 않습니다.
- **`--add-dir`는 세션 전용 루트 플래그입니다**: `omp render-system --add-dir ...`는 `Unknown option '--add-dir'` 오류를 반환합니다. 추가 워크스페이스 주입은 실제 세션 실행(`omp -p --add-dir ...`)에서 확인해야 합니다.
- **`omp config set` / `reset`은 전역 층에 기록합니다**: 프로젝트 `.omp/config.yml`에 이미 같은 키가 있으면 병합 결과에서는 프로젝트 값이 우선할 수 있으므로, `check.py`처럼 프로젝트에 없는 키(`grep.contextBefore`)로 왕복을 확인하거나 `--scope=global`로 검증하는 것이 정확합니다.
