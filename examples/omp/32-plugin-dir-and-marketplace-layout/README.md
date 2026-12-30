# OMP-32: `--plugin-dir` 로컬 플러그인 번들 레이아웃, `omp plugin` 진단 및 확장 화이트리스트

- **난이도**: ★★☆ · **모델**: 불필요(`FakeLLM` 자동 검증) · **기준**: `omp/19.8.11`

## 목적

`omp 19.8.11`의 로컬 플러그인 디렉터리(`--plugin-dir <path>`)가 실제로 인식하는 멀티 리소스 번들 구조와 마켓플레이스/플러그인 CLI(`omp plugin list --json`, `omp plugin doctor --json`), 그리고 프로젝트 확장 자동 발견을 제어하는 보안 플래그(`--no-extensions`, `-e`, `--trusted-extension`)의 상호작용을 end-to-end로 검증합니다.

## `omp 19.8.11` `--plugin-dir` 실제 인식 레이아웃

`--plugin-dir <path>`로 주입된 디렉터리는 OMP의 플러그인 발견 파이프라인(`origin: "plugin-dir"`, `id: "<name>@__local__"`)에 편입되며 아래 6종 리소스를 자동 로드합니다(내부 `${OMP_PLUGIN_ROOT}`·`${CLAUDE_PLUGIN_ROOT}` 변수 자동 치환 지원).

| 경로 | 역할 | 비고 |
|---|---|---|
| `.omp-plugin/plugin.json` (또는 `.claude-plugin/plugin.json`) | 플러그인 메타데이터 매니페스트 (`name`, `version`, `description`) | `skills`/`commands`/`mcpServers` 커스텀 경로 오버라이드 가능 |
| `skills/<name>/SKILL.md` | 도메인 스킬 | 시스템 프롬프트에 등록, `${OMP_PLUGIN_ROOT}` 치환 |
| `rules/*.md` (`.mdc`) | 규칙(`alwaysApply: true` 또는 TTSR) | `alwaysApply: true` 규칙은 시스템 프롬프트에 즉시 주입 |
| `commands/*.md` | 슬래시 커맨드 | `/<plugin>:<cmd>` 이름으로 등록, `$ARGUMENTS`·`${OMP_PLUGIN_ROOT}` 치환 |
| `tools/*.ts` (`.js`) | 커스텀 도구 모듈 | `export default function(pi) { return { name, parameters, execute }; }` |
| `.mcp.json` | 번들 stdio/HTTP MCP 서버 | `mcp__<plugin>_<server>_<tool>` 형태로 자동 네임스페이스 부여 |

> **참고**: `omp --plugin-dir`는 `omp render-system`의 플래그가 아니라 메인 `omp` 실행 플래그입니다. 또한 `--plugin-dir` 내 실행형 커스텀 도구는 `extensions/`가 아니라 `tools/*.ts` 경로로 자동 로드되며(`--no-extensions` 지정 시 `tools/*.ts` 커스텀 도구 발견도 함께 비활성화됨), 라이프사이클 훅(`before_agent_start`, `tool_call` 등)이 필요한 확장은 `.omp/extensions/`, `-e`, 또는 `--trusted-extension`으로 로드합니다.

## 확장 신뢰 경계 비교

| 실행 옵션 | 프로젝트 `.omp/extensions/` 자동 발견 | 명시 확장 로드 | 용도 |
|---|---|---|---|
| 기본 실행 | **활성** | `-e` 추가 가능 | 신뢰된 개인/팀 저장소 |
| `--no-extensions` | **비활성** | 없음 | 클린 환경·디버깅 |
| `--no-extensions -e <path>` | **비활성** | `-e`만 허용 | 지정 확장만 테스트 |
| `--trusted-extension <abs>` | **자동 비활성** | 절대 경로 화이트리스트만 허용 | CI·엔터프라이즈 잠금 (`-e`·상대 경로는 exit 2 거부) |

## 파일 구성

```text
32-plugin-dir-and-marketplace-layout/
├── README.md
├── check.py                                      # 10 checks
├── local-plugins/
│   └── acme-kit/                                 # --plugin-dir 로컬 멀티 리소스 번들
│       ├── .omp-plugin/plugin.json
│       ├── .mcp.json                             # ${OMP_PLUGIN_ROOT}/mcp_server.py
│       ├── mcp_server.py                         # healthmcp stdio 서버
│       ├── skills/release-checklist/SKILL.md
│       ├── rules/acme-policy.md                  # alwaysApply: true
│       ├── commands/audit.md                     # /acme-kit:audit
│       └── tools/acme_probe.ts                   # 커스텀 도구 acme_probe
├── project/
│   └── .omp/extensions/project-auto.ts           # 자동 발견 대상 확장
└── extra-ext/
    └── trusted-audit.ts                          # -e / --trusted-extension 대상 확장
```

## 실행 방법

```bash
cd examples/omp/32-plugin-dir-and-marketplace-layout
python3 check.py
```

플러그인 상태 조회 CLI 예시:

```bash
omp plugin list --json
omp plugin doctor --json
omp --plugin-dir ./local-plugins/acme-kit -p "/acme-kit:audit billing"
```
