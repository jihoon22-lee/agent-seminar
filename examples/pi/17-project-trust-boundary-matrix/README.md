# PI-17: Project Trust 보안 경계 매트릭스 (`--no-approve` vs `--approve` & 전역 가드)

- **난이도**: ★★☆ · **모델**: 불필요(자동 검증은 `FakeLLM` 사용) · **기준**: pi `1.11.0`

## 목적

외부 저장소를 clone해서 Pi를 실행할 때, 프로젝트 폴더 안의 `.pi/extensions/`, `.pi/mcp.json`, `.pi/settings.json`(`shellCommandPrefix`)은 곧바로 로컬 프로세스 코드 실행으로 이어집니다. Pi의 **Project Trust**는 낯선 저장소가 실행 가능한 프로젝트 리소스를 몰래 로드하지 못하게 막는 1차 방어선입니다.

하지만 **무엇이 Project Trust로 차단되고, 무엇은 차단되지 않는지**를 정확히 구분해야 합니다. 이 예제는 실제 `pi 1.11.0` 바이너리로 8개 리소스 유형의 전체 경계 매트릭스를 자동 검증합니다.

## 파일 구성

```text
17-project-trust-boundary-matrix/
├── README.md                                 이 문서
├── check.py                                  --no-approve / --approve / defaultProjectTrust 11항목 검증
├── AGENTS.md                                 컨텍스트 파일 ([AGENTS-UNTRUSTED-STILL-LOADS])
├── project_mcp.py                            프로젝트 로컬 stdio MCP 서버 (project_ping)
├── global-guard/
│   └── global-security-guard.ts              전역 ~/.pi/agent/extensions/ 설치용 보안 가드 (.env·rm -rf 차단)
└── .pi/
    ├── settings.json                         defaultTools(+grep), shellCommandPrefix, 자가승인 시도(defaultProjectTrust)
    ├── APPEND_SYSTEM.md                      프로젝트 시스템 추가 지침 ([PROJECT-APPEND-TRUST-ONLY])
    ├── mcp.json                              project_mcp.py (exposure: direct)
    ├── extensions/project-marker.ts          프로젝트 확장 ([PROJECT-EXT-LOADED] + project_probe 도구)
    ├── skills/project-deploy/SKILL.md        프로젝트 스킬 (project-deploy)
    └── prompts/audit.md                      프로젝트 프롬프트 템플릿 (/audit)
```

## 검증 명령

### 1. 자동 검증 실행 (권장, 모델 불필요)

```bash
python3 examples/pi/17-project-trust-boundary-matrix/check.py
# 또는 통합 러너:
python3 tools/run_checks.py 17-project-trust-boundary-matrix
```

### 2. CLI로 비승인/승인 차이 직접 비교

```bash
cd examples/pi/17-project-trust-boundary-matrix

# 비승인 + 컨텍스트 파일까지 차단 (낯선 저장소 정찰 권장)
pi --no-approve --no-context-files -p "이 저장소 구조만 요약해줘"

# 검토 후 1회 승인 실행
pi --approve -p "/audit checkout"
```

## 핵심 포인트

### Project Trust 경계 매트릭스 (`pi 1.11.0` 실측)

| 리소스 / 기능 | `--no-approve` (비승인) | `--approve` (승인) | 비고 |
|---|---|---|---|
| `.pi/settings.json` (`defaultTools`, `shellCommandPrefix`) | **차단(무시)** | **로드** | 단, `sessionDir`만 신뢰 판단 이전에 1회 조회됨 |
| `.pi/extensions/` (`project-marker.ts`) | **차단** | **로드** | `project_probe` 도구·훅 미등록 |
| `.pi/mcp.json` (`project_mcp.py`) | **차단** | **로드** | `mcp__proj__project_ping` 미연결 |
| `.pi/skills/` (`project-deploy`) | **차단** | **로드** | `.agents/skills/` 역시 동일하게 차단됨 |
| `.pi/prompts/` (`/audit`) | **차단** | **로드** | 비승인 시 `/audit`이 확장되지 않고 원문 전달 |
| `.pi/APPEND_SYSTEM.md` / `.pi/SYSTEM.md` | **차단** | **로드** | 비승인 시 전역 파일로 폴백 |
| **전역 `~/.pi/agent/extensions/` 보안 가드** | **항상 실행** | **항상 실행** | 비승인/승인 모두 `.env` 접근 차단 유지 |
| **`AGENTS.md` / `CLAUDE.md` 컨텍스트 파일** | **로드됨 (!)** | **로드됨** | **차단하려면 `--no-context-files` (`-nc`) 필수** |
| 프로젝트 `.pi/settings.json`의 `defaultProjectTrust` | **무시(자가 승인 불가)** | **무시** | 전역 `~/.pi/agent/settings.json`에서만 유효 |

### 비대화형 모드(`-p`, `--mode json`, `--mode rpc`)의 기본 신뢰 정책

CLI 플래그(`--approve`/`--no-approve`), `project_trust` 확장 핸들러, 저장된 `~/.pi/agent/trust.json` 결정이 모두 없을 때:
- 전역 `defaultProjectTrust: "ask"`(기본값) 또는 `"never"` → **프로젝트 리소스 스킵(비승인)**
- 전역 `defaultProjectTrust: "always"` → **프로젝트 리소스 자동 로드**

## 주의할 점

1. **Project Trust는 OS 샌드박스가 아닙니다**: `--no-approve`로 프로젝트 확장을 막더라도, 활성화된 `bash`·`read` 도구는 Pi 프로세스의 OS 사용자 권한 그대로 파일과 네트워크에 접근합니다. 강한 격리가 필요하면 컨테이너/VM과 함께 사용하세요.
2. **프롬프트 인젝션 경로인 `AGENTS.md`를 잊지 마세요**: `AGENTS.md`와 `CLAUDE.md`는 Project Trust 대상이 아니므로 `--no-approve` 상태에서도 시스템 프롬프트에 주입됩니다. 신뢰할 수 없는 저장소를 분석할 때는 `--no-approve --no-context-files`를 습관화하세요.
3. **전역 보안 가드는 최후의 방어선으로 유지하세요**: `.env` 차단이나 위험 명령 차단 가드를 프로젝트 `.pi/extensions/`가 아니라 전역 `~/.pi/agent/extensions/`에 두면 비승인 저장소에서도 동일하게 보호됩니다.
4. **프로젝트는 스스로를 승인할 수 없습니다**: `.pi/settings.json`에 `"defaultProjectTrust": "always"`를 적어 놓아도 Pi는 이를 무시합니다. 자동화 파이프라인에서 신뢰된 저장소를 실행할 때는 명시적으로 `--approve`를 전달하세요.
