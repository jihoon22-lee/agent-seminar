# agent-seminar

**AI 에이전트 확장하기 — 멀티 하네스 세미나 자료 (`opencode v2` · `pi` · `omp` · `opencode v1` 아카이브)**

코딩 에이전트에 팀의 지식, 외부 시스템, 강제 규칙을 붙이는 방법을 **네 가지 하네스별 독립 60분 세미나 덱, 가이드, 자동 검증 예제(`check.py`)**로 정리한 저장소입니다.

- **메인 포털 (발표 자료 선택 & 비교 매트릭스)**: https://jihoon22-lee.github.io/agent-seminar/
- **예제 총괄 목록**: [examples/README.md](examples/README.md)

## 하네스별 자료 바로가기

| 하네스 | 검증 버전 | 핵심 성격 | 슬라이드 | 가이드 | 예제 |
|---|---|---|---|---|---|
| **opencode v2** | `v2.6.7` | 공유 백그라운드 서비스, Managed Policy, Code Mode MCP(`execute`), 내장 `Plugin.define`, `--worktree` | [slides/opencode-v2/](slides/opencode-v2/index.html) | [docs/opencode-v2/guide/](docs/opencode-v2/guide/) | [examples/opencode-v2/](examples/opencode-v2/README.md) (14개) |
| **pi** | `1.11.0` | 미니멀 코어(도구 4개), Project Trust, Prompt Templates, 4종 MCP Exposure + QuickJS Codemode, TS Extensions, Pi Packages, RPC | [slides/pi/](slides/pi/index.html) | [docs/pi/guide/](docs/pi/guide/) | [examples/pi/](examples/pi/README.md) (14개) |
| **omp (Oh-My-Pi)** | `19.8.11` | IDE급 내장 도구(LSP/AST/DAP/Eval), `config.yml`·멀티모델 라우팅, **TTSR 실시간 스트림 룰**, Skillshare, Worktree 서브에이전트, `--output-schema` | [slides/omp/](slides/omp/index.html) | [docs/omp/guide/](docs/omp/guide/) | [examples/omp/](examples/omp/README.md) (14개) |
| **opencode v1** *(아카이브)* | `1.19.5` | 단발 CLI/TUI, `opencode.json`, 스킬/MCP(Python·Node·uvx·Rust)/v1 플러그인 풀세트(Windows·폐쇄망 팁 포함) | [slides/opencode-v1/](slides/opencode-v1/index.html) | [docs/opencode-v1/guide/](docs/opencode-v1/guide/) | [examples/opencode-v1/](examples/opencode-v1/README.md) (52개) |

> **공용 스킬 팁**: `opencode v2`, `pi`, `omp` 세 하네스 모두 **`.agents/skills/<name>/SKILL.md`**를 공통으로 탐지합니다. 여러 하네스를 함께 쓰는 팀이라면 공용 절차 스킬을 `.agents/skills/`에 두어 재사용하세요.

## 로컬에서 포털 & 슬라이드 보기 / 빌드하기

```bash
# 포털 + 4개 덱 전체 빌드 및 링크·플레이스홀더 무결성 검증
python3 tools/build_slides.py --check

# 로컬 웹 서버로 메인 포털 열기 (http://127.0.0.1:8000/)
python3 -m http.server 8000 -d slides
```

### 발표 자료 조작법

| 키 | 동작 |
|---|---|
| `→` `Space` / `←` | 다음 / 이전 |
| 숫자 + `Enter` | 해당 슬라이드로 이동 |
| `S` | 60분 짧은 버전 토글 ("심화" 슬라이드 건너뛰기, 덱별로 독립 저장) |
| `O` / `N` / `P` / `F` | 전체 보기 / 발표자 메모 / 발표자 창 / 전체 화면 |
| `H` | 하네스 선택 메인 포털로 복귀 |
| `?` | 단축키 도움말 |

## 예제가 내 PC에서 도는지 자동 검증하기

모든 `check.py`는 실제 사용자 홈 설정(`~/.config/opencode`, `~/.pi/agent`, `~/.omp/agent`), 세션 기록, 백그라운드 서비스(`opencode service`)를 **전혀 건드리지 않고** 임시 폴더에서 격리 실행됩니다. 모델 호출이 필요한 테스트는 공용 로컬 모의 LLM([tools/fake_llm.py](tools/fake_llm.py))을 사용해 인터넷과 모델 한도 없이 결정적으로 통과합니다.

```bash
# 신규 3개 하네스 전체 검증 (42개 예제, 약 1~2분)
python3 tools/run_checks.py opencode-v2 pi omp

# 특정 하네스만 검증
python3 tools/run_checks.py opencode-v2
python3 tools/run_checks.py pi
python3 tools/run_checks.py omp

# 아카이브된 opencode v1 검사 (v2 환경에서는 정적 무결성 검사만 수행; v1 바이너리가 있으면 OPENCODE_V1_BIN 지정)
python3 tools/run_checks.py opencode-v1
```

## 저장소 구조

```text
agent-seminar/
├── slides/
│   ├── index.html                  # 빌드된 메인 포털 (GitHub Pages 루트)
│   ├── {opencode-v2,pi,omp,opencode-v1}/index.html
│   ├── assets/                     # 공용 deck.css, deck.js, portal.css, 서브셋 글꼴
│   └── src/                        # portal/ 및 하네스별 슬라이드 원본
├── docs/{opencode-v2,pi,omp,opencode-v1}/
│   ├── presenter-notes.md          # 하네스별 60분 발표 준비 메모
│   └── guide/                      # 글로 읽는 상세 가이드
├── examples/{opencode-v2,pi,omp,opencode-v1}/
└── tools/                          # build_slides.py, fake_llm.py, harness_test.py, octest.py, run_checks.py
```

## 라이선스

[MIT](LICENSE) · 글꼴은 IBM Plex Sans KR / IBM Plex Mono(SIL OFL 1.1)의 서브셋이며 자세한 내용은 [slides/assets/fonts/README.md](slides/assets/fonts/README.md)에 있습니다.
