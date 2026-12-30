# 3. 스킬(`skill://`)과 MCP 서버 연결

이 문서는 **omp/19.8.11**에서 팀 지식을 스킬로 묶고, 외부 시스템을 MCP로 연결하는 방법을 다룹니다. 앞부분은 스킬의 탐지·작성·통제, 뒷부분은 MCP의 설정·도구 이름·접근 제한·장애 대응입니다.
"직접 검증"이라고 적은 동작은 예제의 `check.py`가 실제 바이너리로 확인했습니다. 내장 문서만 근거인 내용은 "공식 문서 기준"이라고 따로 밝힙니다.

관련 예제: [OMP-05 스킬 탐지·필터링](../../../examples/omp/05-skills-and-filtering/) · [OMP-07 MCP와 `--only-mcp`](../../../examples/omp/07-mcp-and-only-mcp/) · [OMP-23 도메인 스킬 팩·거버넌스](../../../examples/omp/23-skill-domain-pack-and-governance/) · [OMP-24 stdio+HTTP MCP와 함정](../../../examples/omp/24-mcp-http-dual-servers-and-pitfalls/)

---

## 스킬과 MCP, 무엇을 언제 쓰나

| 상황 | 선택 | 이유 |
|---|---|---|
| 절차·체크리스트·팀 용어를 알려 주고 싶다 | 스킬 | 문서만 있으면 되고, 본문은 필요할 때만 읽습니다 |
| 로그 집계처럼 매번 같은 답이 나와야 한다 | 스킬 + 동봉 스크립트 | 계산은 코드가, 해석은 모델이 맡습니다 |
| DB·사내 API처럼 별도 프로세스나 인증이 필요하다 | MCP | 서버가 권한과 입력 검증을 책임집니다 |
| 다른 에이전트 도구와 같은 연동을 나눠 쓴다 | MCP | 표준 프로토콜이라 서버를 다시 만들 필요가 없습니다 |
| 도구 호출을 가로채거나 막아야 한다 | Extension | 스킬과 MCP에는 훅이 없습니다([4장](04-extensions-plugins-and-agents.md)) |

같은 일을 세 방식으로 구현해 비용을 잰 결과는 [5장](05-security-and-troubleshooting.md)에 있습니다.

---

## 스킬 탐지와 점진적 공개 (`OMP-05` · `OMP-23`)

스킬은 `SKILL.md`가 들어 있는 폴더입니다. OMP는 시작할 때 아래 위치를 훑습니다.

| 위치 | 범위 | 비고 |
|---|---|---|
| `.omp/skills/<이름>/SKILL.md` | 프로젝트 | OMP 전용. `description`이 반드시 있어야 합니다 |
| `~/.omp/agent/skills/<이름>/SKILL.md` | 사용자 | 모든 프로젝트에 적용 |
| `.agents/skills/<이름>/SKILL.md` | 프로젝트 공용 | 다른 에이전트 도구와 함께 쓰는 위치 |
| `skills.customDirectories`에 적은 폴더 | 설정으로 추가 | 팀 공용 저장소를 가리킬 때 |

OMP-05는 앞의 `.omp/skills`와 `.agents/skills`를, OMP-23은 `skills.customDirectories`까지 직접 검증했습니다. 공식 문서(`omp://skills.md`) 기준으로 탐지 깊이는 한 단계입니다. `skills/backend/db-guide/SKILL.md`처럼 한 번 더 묶으면 찾지 못합니다.

### 이름과 설명만 먼저, 본문은 나중에

모든 스킬 본문을 처음부터 넣으면 컨텍스트가 금방 찹니다. 그래서 OMP는 세 단계로 나눠 보여 줍니다. 이 방식을 점진적 공개라고 부릅니다.

| 단계 | 모델이 보는 것 | 언제 |
|---|---|---|
| 1 | `name`과 `description` | 매 세션의 시스템 프롬프트 |
| 2 | `SKILL.md` 본문 | 모델이 `skill://log-analysis`를 `read`하거나 사용자가 `/skill:log-analysis`를 입력할 때 |
| 3 | 동봉 파일 | 본문이 가리키는 `skill://code-review/references/rubric.md` 등을 읽을 때 |

`skill://`은 스킬 폴더를 가리키는 OMP 내부 주소입니다. 실제 경로를 몰라도 되므로 스킬을 다른 위치로 옮겨도 본문을 고칠 필요가 없습니다. 공식 문서 기준으로 절대 경로와 `..`은 거부됩니다.

지금 무엇이 노출되는지는 모델을 부르지 않고 확인할 수 있습니다.

```bash
cd examples/omp/23-skill-domain-pack-and-governance
omp render-system -p
```

OMP-23은 이 출력에 스킬 네 개의 이름과 설명만 있고, 본문·루브릭·템플릿에 심어 둔 표식 문자열은 없다는 것을 확인합니다.

> **함정 — `/skill:<이름>`을 어디에 쓰는가**: 공식 문서 기준으로 `-p` 실행에서도 동작하지만, 명령줄 인자로 준 프롬프트에서만 펼쳐집니다. 표준 입력이나 `@파일`로 넣은 텍스트 안에서는 일반 문자열로 남습니다.

---

## 도메인 스킬 팩 만들기 (`OMP-23`)

OMP-23은 네 가지 업무 스킬을 한 묶음으로 만듭니다. 스킬마다 함께 넣은 파일의 종류가 다릅니다.

```text
.omp/skills/
├── code-review/    SKILL.md + references/rubric.md      # 판단 기준
├── adr-writer/     SKILL.md + templates/adr.md          # 산출물 양식
└── log-analysis/   SKILL.md + scripts/analyze_log.py    # 결정적 집계
.agents/skills/
└── secret-scan/    SKILL.md + scripts/scan_secrets.py   # 종료 코드 계약
extra-team-skills/
└── incident-triage/SKILL.md                             # customDirectories로 추가
```

| 동봉 파일 | 넣는 것 | 본문에 적을 말 |
|---|---|---|
| `references/` | 길지만 가끔만 필요한 기준 | "심각도를 매길 때 rubric을 읽으세요" |
| `templates/` | 결과물의 틀 | "이 양식을 복사해 채우세요" |
| `scripts/` | 틀리면 안 되는 계산 | "직접 세지 말고 이 스크립트를 실행하세요" |

### 계산은 스크립트에 맡긴다

`log-analysis`의 본문은 로그를 통째로 읽지 말라는 말로 시작합니다.

```markdown
# 로그 분석 절차 (2단계 드릴다운)

1. 원시 로그 파일 전체를 `read`로 컨텍스트에 통째로 불러오지 마세요.
2. **1단계 전체 스캔**: `scripts/analyze_log.py <logfile> --window 5m --top 5`를 실행해 ERROR 급증 시간대와 상위 오류 패턴을 JSON으로 확보합니다.
3. **2단계 전조 드릴다운**: 급증 직전 5~10분 구간을 `--from`, `--to`, `--component`, `--window 1m` 옵션으로 좁혀 선행 WARN 패턴을 확인합니다.
4. 집계 수치(스크립트 출력)와 원인 해석(추론)을 구분해 보고서를 작성합니다.
```

예제 로그에서는 항상 같은 결과가 나옵니다. 10:40~10:55 구간의 ERROR 24건과, 그 직전 5분의 db WARN 6건입니다. 모델이 눈으로 세면 이런 재현성을 기대하기 어렵습니다.

### 종료 코드의 뜻을 본문에 적는다

`secret-scan`은 비밀값을 찾으면 `1`로 끝납니다. 설명이 없으면 모델이 이를 실행 실패로 오해해 같은 명령을 반복할 수 있습니다. 그래서 본문에 계약을 써 둡니다.

```markdown
2. 종료 코드 계약을 정확히 해석하세요:
   - `0`: 탐지된 시크릿 없음 (통과)
   - `1`: 1건 이상 시크릿 탐지됨 (정상 스캔 결과 — stdout의 JSON을 파싱해 보고)
   - `2`: 경로 오류 또는 읽지 못한 파일이 있음 (결과가 불완전하므로 `errors`에 적힌 파일을 함께 보고)
3. 스크립트 출력은 모든 매칭 값을 `앞3글자***(N chars)` 형태로 마스킹합니다. 보고서에도 절대 원문 추정값을 적지 마세요.
```

읽지 못한 파일을 조용히 건너뛰고 `0`을 돌려주면 "깨끗함"으로 오해합니다. 검사하지 못한 것이 있으면 실패로 알려야 합니다.

마스킹도 스크립트 안에서 합니다. 원문이 도구 결과에 한 번이라도 들어가면 모델 요청과 세션 파일에 남기 때문입니다.

---

## 좋은 `description`과 나쁜 `description` (`OMP-23`)

첫 단계에서 모델이 보는 것은 설명 한 줄뿐입니다. 이 한 줄에 없는 단어로는 스킬을 떠올릴 수 없습니다.

| 구분 | `description` | "블루문이 뭐야?"라고 물으면 |
|---|---|---|
| 나쁨 | `팀 업무에 도움을 줍니다.` | 질문과 이어지는 단어가 시스템 프롬프트에 없습니다 |
| 좋음 | `사내 프로젝트 코드명과 팀 용어('블루문', '에버그린', '카나리 게이트')의 정의·담당 팀을 조회합니다. "블루문이 뭐야", "팀 용어 설명" 요청에 사용합니다.` | '블루문'과 '팀 용어'가 그대로 보입니다 |

OMP-23은 두 버전을 각각 띄워 시스템 프롬프트를 비교합니다. 본문은 양쪽 모두 숨겨져 있고, 트리거 단어는 좋은 쪽에만 나타납니다. 이 검사는 "모델이 무엇을 보는가"를 확인한 것이며, 특정 모델이 스킬을 고르는 비율을 잰 것은 아닙니다.

설명을 쓸 때는 세 가지를 넣으세요.

1. 무엇을 하는지 — 동사로 끝나는 한 문장
2. 어떤 말을 들으면 쓰는지 — 사용자가 실제로 할 법한 표현을 따옴표로
3. 알아 두면 좋은 제약 — 읽기 전용, 종료 코드, 필요한 입력 등

---

## 스킬 거버넌스: 무엇을 보여 주고 감출지 (`OMP-23`)

스킬이 늘어나면 설명만으로도 프롬프트가 길어지고 비슷한 스킬끼리 헷갈립니다. 설정 키 네 개로 조절합니다.

| 설정 키 | 효과 | 어울리는 상황 |
|---|---|---|
| `skills.ignoredSkills` | 이름이나 글롭에 맞는 스킬을 뺍니다 | 한두 개만 끄고 싶을 때 |
| `skills.includeSkills` | 맞는 것만 남깁니다 | CI처럼 범위를 고정할 때 |
| `skills.manualSkills` | 목록에서 감추되 `/skill:<이름>` 호출은 됩니다 | 사람이 시킬 때만 쓰는 절차 |
| `skills.customDirectories` | 탐지 위치를 더합니다 | 팀 공용 스킬 저장소 |

```yaml
# .omp/config.yml — 코드 리뷰와 로그 분석만 노출
skills:
  includeSkills: [code-*, log-*]
```

```yaml
# 자동 노출은 끄고, 사람이 /skill:code-review 로 부를 때만 사용
skills:
  manualSkills:
    - code-review
```

한 번의 실행에만 적용하려면 플래그를 씁니다.

| 플래그 | 결과(OMP-23에서 확인) |
|---|---|
| `--skills "log-*,secret-*"` | `log-analysis`와 `secret-scan`만 남습니다 |
| `--no-skills` | 네 스킬이 모두 빠집니다 |
| `--no-skills --skill .agents/skills/secret-scan` | 탐지는 끄고 지정한 하나만 넣습니다 |

`--no-skills --skill <경로>` 조합은 CI에서 유용합니다. 저장소에 누가 스킬을 추가해도 파이프라인이 보는 스킬은 바뀌지 않습니다.

> **함정 — 배열은 합쳐지지 않습니다**: 공식 문서 기준으로 프로젝트의 `skills.*` 배열은 전역 배열을 대체합니다. 전역에서 `ignoredSkills`로 막아 둔 스킬이 프로젝트 설정 때문에 다시 보일 수 있으니, `omp config list --json`으로 최종 값을 확인하세요.

> **함정 — 같은 이름의 스킬**: 공식 문서 기준으로 `.omp`(우선순위 100)가 `.agents`(70)보다 앞섭니다. 이름은 같은데 내용이 다르면 밀린 쪽은 `<namespace>/<이름>`으로 남습니다. 두 곳에 비슷한 스킬을 두지 않는 편이 안전합니다.

---

## Skillshare로 스킬 배포하기 (CLI 도움말 기준)

Skillshare는 OMP의 스킬 레지스트리입니다. 기본 주소는 `https://skills.omp.sh`이고 `skills.registryUrl`이나 `--registry`로 바꿉니다. 이 절의 명령은 `omp skill --help`와 내장 문서에서 옮겼습니다. 외부 네트워크와 계정이 필요해 예제에서 실제로 설치·배포하지는 않았습니다.

```bash
# 찾고 설치하기
omp skill search "pdf" --sort downloads
omp skill install @alice/pdf-tools
omp skill install -g @alice/pdf-tools@^1.2     # 사용자 전역에 설치

# 배포하기 전에 검사만
omp skill publish ./skills/pdf-tools --dry-run

# 버전을 올리고 배포
omp skill version minor && omp skill publish

# CI용 토큰: 패키지와 기한을 제한
omp skill token create ci --package @alice/pdf-tools --expires 90
```

- 프로젝트에 설치한 버전은 `.omp/skills.lock.json`에 고정됩니다. 이 파일을 커밋하면 팀원이 같은 버전을 씁니다.
- 스크립트가 든 스킬은 설치할 때 확인을 받습니다. `-y`는 이 확인을 건너뛰므로 내용을 검토한 패키지에만 쓰세요.
- 자격 증명처럼 보이는 문자열이 있으면 배포가 막힙니다. `--allow-secrets`로 넘기기 전에 정말 예시 값인지 확인하세요.

사내 전용 스킬이라면 레지스트리보다 Git 저장소와 `skills.customDirectories` 조합이 단순합니다.

---

## `mcp.json`: stdio와 Streamable HTTP (`OMP-24`)

MCP(Model Context Protocol)는 에이전트가 외부 프로그램의 기능을 도구로 불러 쓰는 표준 방식입니다. 프로젝트 설정은 `.omp/mcp.json`, 사용자 설정은 `~/.omp/agent/mcp.json`에 둡니다.

```json
{
  "mcpServers": {
    "tickets": {
      "type": "stdio",
      "command": "python3",
      "args": ["tickets_mcp.py"]
    },
    "lintcli": {
      "type": "stdio",
      "command": "python3",
      "args": ["lint_cli_mcp.py"]
    }
  }
}
```

원격 서버는 `type`을 `http`로 하고 헤더에 인증 정보를 넣습니다. OMP-24는 로컬에 띄운 HTTP 서버로 `Authorization` 헤더가 실제로 전달되는지 확인합니다.

```json
{
  "mcpServers": {
    "runbooks": {
      "type": "http",
      "url": "http://127.0.0.1:8765/mcp",
      "headers": { "Authorization": "Bearer ${OPS_TOKEN}" }
    }
  }
}
```

| 전송 방식 | 고르는 기준 | 주의할 점 |
|---|---|---|
| `stdio` | 내 컴퓨터의 CLI·SQLite·파일 | OMP가 프로세스를 직접 띄웁니다. 표준 출력은 프로토콜 전용입니다 |
| `http` | 팀이 함께 쓰는 사내 서비스 | 인증과 TLS를 서버가 책임져야 합니다 |
| `sse` | 예전 서버와의 호환 | 공식 문서는 새 서버에 `http`를 권합니다 |

### 토큰을 파일에 적지 않는 방법 (공식 문서 `omp://mcp-config.md` 기준)

| 적는 방법 | 결과 |
|---|---|
| `"Bearer ${OPS_TOKEN}"` | 환경 변수로 바꿉니다. 변수가 없으면 문자열이 그대로 남습니다 |
| `"${OPS_URL:-http://127.0.0.1:8765/mcp}"` | 변수가 없을 때 쓸 기본값을 줍니다 |
| `"!명령"`으로 시작하는 값 | 명령을 실행해 출력값을 씁니다. HTTP 401·403을 받으면 다시 실행해 한 번 재시도합니다 |

> **보안 — 저장소의 `mcp.json`은 실행 파일입니다**: `stdio` 항목은 임의의 명령을 실행하고, `!명령`도 마찬가지입니다. OMP는 폴더별 신뢰 여부를 묻지 않으므로, 처음 받은 저장소는 `.omp/mcp.json`을 먼저 읽거나 `mcp.enableProjectConfig: false`로 여세요.

---

## 도구 이름과 `tools.commands` (`OMP-07` · `OMP-24`)

MCP 도구의 정식 이름은 `mcp__<서버>_<도구>`입니다. 서버 앞에는 밑줄이 두 개, 서버와 도구 사이에는 한 개입니다.

| 서버 / 도구 | 등록되는 이름 |
|---|---|
| `tickets` / `get_ticket` | `mcp__tickets_get_ticket` |
| `runbooks` / `service_health` | `mcp__runbooks_service_health` |
| `echo` / `echo_it` | `mcp__echo_it` (도구 이름 앞의 중복된 `echo_`를 제거) |

마지막 줄과 "64자를 넘으면 잘라 내고 해시를 붙인다"는 규칙은 공식 문서(`omp://approval-mode.md`) 기준입니다. `tools.approval`에 이름을 적을 때는 추측하지 말고 실제 등록된 이름을 확인하세요.

### 기본값에서는 도구 배열에 보이지 않는다

처음 쓰는 분이 가장 많이 당황하는 부분입니다. `tools.commands`의 기본값은 `true`이고, 이때 MCP 도구는 모델 요청의 `tools` 배열에 들어가지 않습니다. 대신 `bash`로 부르는 명령으로 등록되고, 시스템 프롬프트에는 짧은 목록만 실립니다.

| | `tools.commands: true` (기본) | `tools.commands: false` |
|---|---|---|
| 모델 요청의 `tools` 배열 | `mcp__*` 없음 | `mcp__*` 스키마가 전부 들어감 |
| 호출 방법 | `bash`에서 명령으로 실행 | 도구를 직접 호출 |
| 매 요청의 `tools` 크기(OMP-33 실측) | 11개, 21,384 B | 21개, 30,849 B |
| 어울리는 경우 | 도구가 많고 가끔만 쓸 때 | 도구가 적고 매번 쓰거나, 테스트에서 호출을 고정할 때 |

OMP-33의 차이에는 MCP 도구 다섯 개뿐 아니라, 자주 쓰지 않는 내장 도구가 함께 명령으로 옮겨 간 몫도 들어 있습니다. `bash` 도구가 없는 세션에서는 명령으로 부를 수 없으므로 켜진 도구가 모두 배열에 직접 들어갑니다. 공식 문서 기준으로 명령으로 부른 도구도 승인은 원래 이름과 등급으로 판정합니다. `bash`를 허용했다고 MCP 도구까지 저절로 허용되지는 않습니다.

등록 상태는 다음 명령으로 봅니다.

```bash
TICKETS_DB=/tmp/omp24-tickets.db omp render-system --tool-prompts
```

---

## 어떤 서버를 불러올지 제한하기 (`OMP-07` · `OMP-24`)

| 방법 | 범위 | OMP-24에서 확인한 결과 |
|---|---|---|
| `--only-mcp tickets` | 이번 실행 | `tickets`만 남고 `lintcli`·`runbooks`는 빠집니다 |
| `mcp.allowedServers: [runbooks]` | 설정 파일 | 적은 서버만 불러옵니다 |
| `mcp.enableProjectConfig: false` | 설정 파일 | 프로젝트의 서버 세 개를 모두 무시합니다 |
| `disabledServers` (사용자 `mcp.json`) | 사용자 전체 | 어느 출처든 이름이 같으면 막습니다(공식 문서 기준) |

작업에 필요한 서버만 여는 습관을 들이세요. OMP-34의 PR 감사는 배포용 `deploy_ops`가 설정에 있어도 `--only-mcp pr_ci`로 실행합니다. 불러오지 않은 도구는 모델이 실수로 부를 수도 없습니다.

> **함정 — 이름을 틀려도 오류가 없습니다**: 공식 문서 기준으로 `--only-mcp`에 없는 서버 이름을 적으면 조용히 건너뜁니다. 도구가 하나도 안 보이면 오타부터 의심하세요.

---

## CI와 테스트에서 필요한 두 가지 설정 (`OMP-24`)

기본값은 개발자가 터미널에서 쓸 때에 맞춰져 있습니다. 임시 DB나 임시 포트를 쓰는 자동화에서는 다음처럼 바꿉니다.

```yaml
mcp:
  shared: false
  startupTimeoutMs: 5000
```

| 설정 | 기본값 | 바꾸는 이유 |
|---|---|---|
| `mcp.shared` | `true` | 여러 OMP가 서버 프로세스와 도구 목록을 함께 씁니다. 테스트끼리는 섞이지 않게 끕니다 |
| `mcp.startupTimeoutMs` | `250` | 첫 도구 탐색을 기다리는 시간입니다. Python 서버는 0.25초 안에 못 뜨는 일이 흔합니다 |

공식 문서 기준으로 `-p` 같은 출력 모드는 첫 턴 전에 서버를 최대 30초까지 더 기다립니다. 필수 서버가 뜨지 않았을 때 경고 대신 실패하게 하려면 환경 변수 `OMP_MCP_REQUIRE_READY=1`을 줍니다(종료 코드 1).

---

## 안전한 MCP 서버 만들기 (`OMP-24`)

모델이 보내는 인자는 외부 입력입니다. 프롬프트에 "읽기만 하세요"라고 쓰는 대신, 서버가 쓰기를 못 하게 만드세요.

### 읽기 전용 SQLite: 잠금을 두 번 건다

```python
def open_readonly(db_path: Path) -> sqlite3.Connection:
    resolved = Path(db_path).resolve()
    conn = sqlite3.connect(f"file:{resolved.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    return conn
```

`mode=ro`는 파일을 읽기 전용으로 열고, `query_only`는 연결에서 쓰기 문장을 거부합니다. OMP-24는 이 연결로 `DELETE`와 `CREATE`를 시도해 둘 다 `OperationalError`가 나는지 확인합니다. 자유로운 SQL을 받는 도구 대신 `search_tickets`, `get_ticket`, `ticket_stats`처럼 용도가 정해진 도구를 두고, 값은 `?` 자리표시자로 넘깁니다.

### CLI 래퍼: 셸을 거치지 않는다

```python
if raw.startswith("-"):
    return None, f"옵션 주입 거부: '{raw}'는 '-'로 시작할 수 없습니다."
if SHELL_META_RE.search(raw):
    return None, f"허용되지 않는 셸 메타문자가 포함되어 있습니다: '{raw}'"
…
proc = subprocess.run(
    [sys.executable, str(LINTER), "--", str(target)],
    capture_output=True,
    text=True,
    encoding="utf-8",
    shell=False,
    timeout=10,
    check=False,
)
```

| 공격 입력 | 막는 장치 |
|---|---|
| `--help` | `-`로 시작하는 값을 거부하고, 실행할 때도 `--` 뒤에 둡니다 |
| `../../etc/passwd` | 절대 경로와 `..`을 거부하고, 풀어낸 경로가 작업 폴더 안인지 다시 봅니다 |
| `services/payment.py; echo PWNED` | 메타문자를 거부하고 `shell=False`로 실행합니다 |

---

## 장애 격리와 `isError` 복구 (`OMP-24`)

### 서버 하나가 죽어도 세션은 계속된다

OMP-24는 정상 서버 세 개 옆에 고장 난 서버 두 개를 붙입니다. 하나는 줄바꿈 없는 로그를 응답 앞에 붙여 초기화 메시지를 깨뜨리고, 하나는 필요한 환경 변수가 없다며 바로 종료합니다. 세션은 유지되고 정상 서버의 도구도 모두 등록됩니다. HTTP 서버가 401을 돌려줄 때도 그 서버만 빠지고 `tickets`는 계속 동작합니다.

바꿔 말하면, 도구가 빠져도 세션은 성공한 것처럼 보입니다. 자동화에서는 필요한 도구가 실제로 있는지 따로 확인하세요.

> **함정 — 표준 출력에 디버그 문구를 섞지 마세요**: stdio 서버의 표준 출력은 JSON-RPC 전용입니다. 19.8.11로 따로 실험해 보니 줄바꿈으로 끝나는 로그 한 줄은 무시되었습니다. 하지만 줄바꿈 없이 찍은 문구는 다음 응답과 한 줄로 붙어 그 응답을 못 쓰게 만들었습니다. 초기화 응답이면 서버가 로드되지 않고, 도구 호출의 응답이면 서버의 `timeout`까지 기다렸다가 실패합니다. 클라이언트마다 관대한 정도도 다르니 로그는 항상 `sys.stderr`로 보내세요.

### 오류 메시지에 다음 행동을 적는다

도구가 실패하면 예외로 죽지 말고 `isError: true`와 안내문을 돌려줍니다.

```python
def _err(message: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": message}], "isError": True}
```

| 잘못된 호출 | 돌려주는 힌트 | 이어진 정상 호출 |
|---|---|---|
| 없는 티켓 `#9999` | 조회 가능한 ID 목록 | `#1001` |
| `../check.py` | 작업 폴더 안의 상대 경로만 허용 | `services/billing.py` |
| 없는 런북 | 가능한 런북 ID 목록 | `billing-fullscan` |

"찾을 수 없습니다"로 끝나는 메시지는 모델이 추측으로 다시 부르게 만듭니다. 가능한 값을 함께 주면 다음 호출에 쓸 정보가 생깁니다.

---

## 직접 해 보기

```bash
# 1. 스킬: 노출되는 메타데이터를 보고, 번들 스크립트를 직접 실행
cd examples/omp/23-skill-domain-pack-and-governance
omp render-system -p
python3 check.py

# 2. MCP: 임시 DB를 만들고 등록된 도구 확인 (저장소 안에 .db를 만들지 마세요)
cd ../24-mcp-http-dual-servers-and-pitfalls
python3 seed_db.py /tmp/omp24-tickets.db
TICKETS_DB=/tmp/omp24-tickets.db omp render-system --tool-prompts
python3 check.py
```

1. `compare-descriptions/bad-glossary`의 설명을 고쳐 "블루문"이라는 단어가 시스템 프롬프트에 나타나게 해 보세요.
2. `mcp.json`의 서버 이름을 바꾼 뒤 도구 이름이 어떻게 달라지는지 보세요.
3. `.omp/mcp.json`에 `broken_mcp.py`를 세 번째 서버로 추가한 뒤, 정상 서버의 도구가 그대로 남는지 확인해 보세요.

---

## 다음 단계

- [4장: Extension, 플러그인, 서브에이전트](04-extensions-plugins-and-agents.md) — 도구 호출 가로채기, 커스텀 도구, 팀 배포용 플러그인, 병렬 위임과 워크트리 격리
- [5장: 보안과 문제 해결](05-security-and-troubleshooting.md) — 승인 모드, 스킬·MCP·Extension 실측 비교, 증상별 해결표
