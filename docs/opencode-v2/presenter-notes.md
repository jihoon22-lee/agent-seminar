# opencode v2 발표 준비 메모 (`v2.6.7`)

발표자가 세미나 전날과 당일에 한 번씩 읽고 그대로 따라 하는 운영 매뉴얼입니다.
발표 시간은 **60분(질문 5분 포함)** 기준이며, 핵심 데모 6개 + 질문·여유 시간용 심화 데모 4개를 모두 모델 한도·인터넷 연결 없이 결정적으로 실행할 수 있도록 구성되어 있습니다.

가이드 본문: [docs/opencode-v2/guide/](guide/) · 전체 34개 예제 목록: [examples/opencode-v2/README.md](../../examples/opencode-v2/README.md)

---

## 전날: 데모 환경 점검 체크리스트

1. **opencode 버전 고정 확인**
   ```bash
   opencode --version
   ```
   `opencode v2.6.7`인지 확인합니다. 발표 전날부터 자동 업데이트로 버전이 바뀌지 않도록 셸에 `export OPENCODE_DISABLE_AUTOUPDATE=1`을 두거나 전역 설정에서 자동 업데이트를 꺼 둡니다.

2. **공유 백그라운드 서비스 상태 확인 및 격리 전략**
   ```bash
   opencode service status
   ```
   OpenCode v2는 기본적으로 사용자 계정의 공유 백그라운드 서비스에 접속합니다. 발표 중 개인 설정·기존 세션·MCP 서버와 섞이지 않도록 아래 원칙을 지킵니다.
   - 자동 검증 데모(`check.py`, `tools/run_checks.py`): 내부적으로 `OpenCodeV2Sandbox`가 `--standalone`과 임시 `XDG_*` 경로를 자동 격리하므로 그대로 실행해도 안전합니다.
   - 수동 CLI 시연(`debug config`, `debug agents`, `run` 등): `debug paths`를 제외한 모든 명령에 **`--standalone`**을 붙입니다.

3. **34개 전체 예제 자동 검증 (약 2~3분, 모델 한도·인터넷 불필요)**
   ```bash
   python3 tools/run_checks.py opencode-v2
   ```
   34개 예제(`V2-01`~`V2-34`)가 모두 `OK`로 통과해야 합니다.
   - v1에서는 `.opencode/` 폴더마다 `@opencode-ai/plugin` npm 설치 때문에 폐쇄망에서 70초씩 멈추는 문제가 있었지만, **v2는 `@opencode/plugin`이 바이너리에 내장**되어 있어 별도 npm 미러나 70초 예열 대기가 전혀 필요 없습니다!
   - 단, `V2-30` 단위 테스트에는 `node`, `V2-03`/`V2-27`/`V2-34`에는 `git`, 모든 `check.py`에는 `python3`가 PATH에 있어야 합니다.

4. **핵심 데모 폴더 예열 및 수동 명령 사전 리허설**
   발표에서 직접 터미널에 띄울 폴더에서 명령이 1~2초 안에 깔끔하게 출력되는지 미리 한 번 돌려 둡니다.
   - [V2-02](../../examples/opencode-v2/02-config-layers-policy/): `opencode --standalone debug config` / `debug agents`
   - [V2-03](../../examples/opencode-v2/03-standalone-worktree/): `python3 check.py`
   - [V2-04](../../examples/opencode-v2/04-skills-hotreload/): `python3 check.py`
   - [V2-05](../../examples/opencode-v2/05-mcp-local-codemode/): `python3 check.py`
   - [V2-07](../../examples/opencode-v2/07-plugin-define-guard/) & [V2-09](../../examples/opencode-v2/09-plugin-policy-events/): `python3 tools/run_checks.py 07-plugin-define-guard 09-plugin-policy-events`
   - 실제 LLM 라이브 데모를 추가로 보여 줄 계획이라면 전날 짧은 질문(`opencode --standalone run --auto "한 줄로 인사해줘"`)으로 API 키와 모델 응답 속도를 확인합니다.

---

## 당일: 화면 · 창 배치

- **발표 슬라이드 열기**: 로컬 웹 서버로 띄우는 것이 가장 안정적입니다(오프라인에서도 동작하며 발표자 창 동기화가 확실합니다).
  ```bash
  cd slides && python3 -m http.server 8000
  ```
  브라우저에서 `http://127.0.0.1:8000/opencode-v2/`(또는 메인 포털 `http://127.0.0.1:8000/`)를 열고 **`F`** 키로 전체 화면 전환합니다.
- **발표자 창 (`P`)**: `P`를 누르면 현재 슬라이드, 발표 메모, 다음 슬라이드 미리보기, 경과 시계가 담긴 별도 창이 열립니다. 이 창을 노트북 화면에, 원래 브라우저 창을 프로젝터에 둡니다. 경과 시계를 클릭하면 `00:00`으로 초기화됩니다.
- **터미널 설정**: 글자 크기를 **20pt 이상**, 고대비 테마(어두운 배경 권장)로 맞추고, 데모별로 터미널 탭을 미리 열어 프롬프트 경로를 짧게 설정해 둡니다.

### 권장 터미널 탭 5개 사전 배치

| 탭 | 미리 이동해 둘 위치 | 대기 명령 |
|---|---|---|
| **탭 1 (슬라이드 서버)** | `slides/` | `python3 -m http.server 8000` (백그라운드 유지) |
| **탭 2 (2·3장 서비스·설정)** | 레포 루트 | `python3 tools/run_checks.py 03-standalone-worktree 02-config-layers-policy` |
| **탭 3 (4·5장 스킬·MCP)** | 레포 루트 | `python3 tools/run_checks.py 04-skills-hotreload 05-mcp-local-codemode` |
| **탭 4 (6장 플러그인)** | 레포 루트 | `python3 tools/run_checks.py 07-plugin-define-guard 09-plugin-policy-events` |
| **탭 5 (심화·Q&A 전용)** | 레포 루트 | `V2-15` · `V2-16` · `V2-23` · `V2-33` 즉석 실행용 |

### 슬라이드 단축키 치트시트

| 키 | 동작 |
|---|---|
| **`S`** | **60분 짧은 버전 토글** (브라우저에 상태 저장됨 — 발표 전 미리 켜 두기!) |
| **`P`** | 발표자 창 열기 (메모 · 다음 슬라이드 · 경과 타이머) |
| **`O`** | 전체 슬라이드 개요(Overview) 보기 |
| **`N`** | 현재 화면 하단에 발표 메모 토글 |
| **`F`** | 전체 화면 토글 |
| **`H`** | 세미나 메인 포털로 복귀 |
| **숫자 + `Enter`** | 특정 슬라이드 번호로 즉시 점프 (`S` 모드에서도 심화·부록 슬라이드로 이동 가능) |

### 발표 10분 전 최종 5점 점검

- [ ] **슬라이드 단축키 확인**: 브라우저에서 `S`(60분 짧은 버전)가 켜져 있고, `P` 발표자 창의 시계가 `00:00`인지 확인.
- [ ] **터미널 가독성**: 프로젝터 뒤쪽에서도 글씨가 읽히는지 확인(20pt+, 프롬프트 축약, 불필요한 개인 알림 방해 금지 모드).
- [ ] **포트·서비스 충돌 없음**: 이전에 수동으로 띄워 둔 `opencode serve --port 4096`이나 잔여 프로세스가 없는지 확인.
- [ ] **오프라인 안전망**: Wi-Fi가 끊겨도 로컬 `http://127.0.0.1:8000/opencode-v2/` 슬라이드와 `python3 tools/run_checks.py` 데모가 정상 동작하는지 1회 확인.
- [ ] **복구 탭 준비**: 데모 실패 시 바로 보여 줄 `examples/opencode-v2/<예제>/README.md` "기대 결과" 탭을 에디터에 열어 두기.

---

## 60분에 맞추기: 짧은 버전 (`S`) 운영 전략

슬라이드 덱은 혼자 읽어도 교과서처럼 이해할 수 있도록 심화 슬라이드(`data-optional`)와 부록까지 넉넉하게 구성되어 있습니다(풀 덱 확장 시 최대 ~100장 규모, 현재 기본 덱 46장 중 핵심 32장 + 심화/부록 14장; 확장 덱 기준 핵심 ~52장). 전체를 그대로 넘기면 60분을 훌쩍 넘깁니다.

- 발표 시작 전에 **`S` 키를 눌러 짧은 버전(핵심 슬라이드 전용)**을 켜 두세요.
- `S` 모드에서는 `data-optional` 표시가 붙은 심화 슬라이드(세부 포팅 사례, HTTP 서버 체크리스트, 추가 플러그인 심화, 부록 치트시트 등)를 자동으로 건너뜁니다. 발표자 창의 "다음 슬라이드" 미리보기도 건너뛴 다음 핵심 장을 보여 줍니다.
- 청중 질문이 들어오면 **숫자 + `Enter`** 또는 `O`(전체 보기)로 심화·부록 슬라이드를 즉시 열어 답하고 다시 돌아오세요.

---

## 장별 60분 시간 배분표 & 비상 컷 순서

짧은 버전(`S`) + 질문 5분 기준 배분입니다.

| 장 | 시간 | 누적 | 핵심 메시지 | 라이브 데모 |
|---|---|---|---|---|
| **1. 들어가며 & v1 → v2 변화** | 6분 | 06분 | 단일 프로세스→공유 서비스, 도구명 변경(`bash`→`shell`), 조용한 함정 3종 | (슬라이드 `V2-01` 정규화 비교) |
| **2. 공유 서비스 · 워크트리** | 8분 | 14분 | `service`/`--standalone`/`serve`, 핫리로드, `--worktree` 격리 | **`V2-03`** `--standalone` & `--worktree` |
| **3. 설정 계층 & 정책** | 9분 | 23분 | 5계층 우선순위(`OPENCODE_CONFIG`·`.opencode/` 주의), `permissions` last-match-wins | **`V2-02`** `debug config` · `debug agents` · `deny` |
| **4. 스킬 & 핫리로드** | 8분 | 31분 | 점진적 공개(`<id>`), `.agents/skills/` 공용화, `permissions` vs `disable-model-invocation` | **`V2-04`** 다중 경로·점진적 공개 |
| **5. MCP v2 & Code Mode** | 10분 | 41분 | 스키마 팽창 0(12개/14KB), `execute` JS 조인, `<tool-repair>`, `"disabled": true` | **`V2-05`** Code Mode + `<tool-repair>` |
| **6. 플러그인 v2 (`Plugin.define`)** | 11분 | 52분 | 내장 `@opencode/plugin`(0초 기동), 26개 `ctx`, AST `permission.evaluate`, `shell.create.before` | **`V2-07`** `.env` 가드 + **`V2-09`** 동적 `deny` |
| **7. 종합 & 팀 도입 마무리** | 3분 | 55분 | 4레이어 다중 방어(`V2-10`/`V2-33`), 3단계 마이그레이션 로드맵 | (슬라이드 요약) |
| **8. 청중 Q&A** | 5분 | 60분 | 부록 치트시트·진단표 + 필요 시 심화 데모 즉시 시연 | (질문별 심화 데모 선택) |

### 시간이 밀릴 때 비상 컷 순서 (위에서부터 적용)

1. **1순위 (3분 절약)**: 4장 `V2-04` 터미널 데모를 건너뛰고 슬라이드의 `<available_skills>` 출력 캡처로 설명.
2. **2순위 (3분 절약)**: 2장 `V2-03` 데모에서 `check.py` 실행을 생략하고 명령 플래그(`--standalone --worktree --archived --format json`) 4개만 짚고 넘어감.
3. **3순위 (3분 절약)**: 6장에서 `V2-09` 실행을 빼고 `V2-07`만 실행한 뒤, `event.resources[]` AST 분해는 코드 슬라이드로 설명.
4. **4순위 (2분 절약)**: 7장 팀 도입 체크리스트를 3줄 구두 요약으로 압축해 최소 5분의 Q&A 시간을 확보.

> **절대 빼지 말아야 할 2개 데모**: **`V2-05`(MCP Code Mode + `<tool-repair>`)**와 **`V2-07`(Plugin.define 0초 기동 + `.env` 차단)**은 청중의 반응이 가장 좋은 하이라이트이므로 끝까지 유지하세요.

---

## 데모 실행 명령어 치트시트 (핵심 + 심화)

### 핵심 데모 6선 (본 발표용)

```bash
# [데모 1] V2-03: --standalone 격리 + --worktree 병렬 작업 공간 (2장)
python3 tools/run_checks.py 03-standalone-worktree

# [데모 2] V2-02: 5계층 설정 소스 배열(debug config) + 에이전트 권한(debug agents) + deny 강제 (3장)
(cd examples/opencode-v2/02-config-layers-policy && opencode --standalone debug config | head -n 35)
python3 tools/run_checks.py 02-config-layers-policy

# [데모 3] V2-04: .opencode/skills + .agents/skills 점진적 공개 (4장)
python3 tools/run_checks.py 04-skills-hotreload

# [데모 4] V2-05: MCP Code Mode(execute) + v1 습관 직접 호출의 <tool-repair> 자동 복구 (5장)
python3 tools/run_checks.py 05-mcp-local-codemode

# [데모 5 & 6] V2-07 (.env 차단) + V2-09 (셸 AST 분해 동적 permission.evaluate) (6장)
python3 tools/run_checks.py 07-plugin-define-guard 09-plugin-policy-events
```

### 심화 · Q&A 대응 데모 4선 (시간 여유 또는 질문 시)

```bash
# [심화 A] V2-15: {env:}/{file:} 치환, apiKey "***" 마스킹, 5계층 충돌 해소, debug paths 주의
python3 tools/run_checks.py 15-config-variables-and-precedence

# [심화 B] V2-16: opencode serve 자동 비밀번호, 401 차단 vs Basic Auth 200, /openapi.json, api/run --server
python3 tools/run_checks.py 16-serve-and-http-api

# [심화 C] V2-23: SQLite 읽기 전용 + CLI 래퍼 듀얼 MCP의 단일 턴 Code Mode 교차 상관 분석
python3 tools/run_checks.py 23-mcp-sqlite-and-cli-wrapper

# [심화 D] V2-33: 4레이어 종합 장애 대응 캡스톤 (Skill + 2종 MCP + Security Plugin + Custom Agent)
python3 tools/run_checks.py 33-combined-incident-response
```

*(추가로 플러그인 마이그레이션 질문에는 `31-plugin-v1-to-v2-porting`, CI/PR 파이프라인 질문에는 `34-combined-pr-gate-worktree`를 바로 실행해 보여 줄 수 있습니다.)*

### 데모별 1분 현장 나레이션 포인트 ("화면에 이 줄이 뜨면 짚어 주세요")

| 데모 | 화면에서 가리킬 핵심 출력 줄 | 청중에게 던질 한 마디 |
|---|---|---|
| **`V2-02`** | `debug config`의 `[{ path, document }]` 배열 + `debug agents`의 `deny` | "v2는 병합된 결과만 보여 주지 않고 어느 층에서 왔는지 출처 배열로 전부 보여 줍니다." |
| **`V2-03`** | `--worktree` 실행 후 원본 디렉터리 무변경 + JSONL `tool_use` | "한 줄 플래그로 메인 브랜치를 전혀 안 건드리는 격리 실험실이 바로 열립니다." |
| **`V2-04`** | 1턴 `<available_skills>`에 본문 미포함 → `skill({ id })` 시 로드 | "`.agents/skills/`에 두면 opencode v2, pi, omp 세 도구가 같은 매뉴얼을 공유합니다." |
| **`V2-05`** | `execute` 1개만 노출 + `glossary_lookup_term` 직접 호출 시 `<tool-repair>` | "도구 100개를 붙여도 스키마 증가는 0이고, 모델이 옛 습관대로 불러도 스스로 고칩니다." |
| **`V2-07`** | 1~2초 만에 `.env` `read`/`shell` 차단 완료 (npm 설치 0초!) | "v1에서 폐쇄망 70초씩 멈추던 npm 설치가 아예 사라졌습니다." |
| **`V2-09`** | `echo prep && git push --force` → `event.resources` 2원소 AST 분해 | "셸 파이프라인을 문자열 정규식이 아니라 AST로 쪼개어 동적 `deny`로 격상합니다." |
| **`V2-15`** | `apiKey: "***"` 마스킹 vs 실제 요청 헤더 원문 전달 + 5계층 역전 | "`OPENCODE_CONFIG`는 프로젝트보다 약하고, `.opencode/`는 하위 직접 파일까지 이깁니다." |
| **`V2-16`** | 비인증 `401` → Basic Auth `200` → `run --server` 세션 공유 | "기본이 HTTP Basic Auth이고, REST API는 반드시 `/api/*` 접두사를 써야 합니다." |
| **`V2-23`** | 단일 `execute` 안에서 SQLite + CLI 래퍼 `Promise.all` 조인 | "v1에서 4~5턴 왕복하던 멀티 서버 교차 분석이 단 1턴의 JS 호출로 끝납니다." |
| **`V2-33`** | `codemode: true` 내부 MCP 호출 감사 + 진단 로그 시크릿 3종 마스킹 | "Code Mode 안쪽 호출까지 `execute.after`가 뚫리지 않고 마스킹·감사합니다." |

---

## 세미나 직후 청중에게 안내할 자습 로드맵

발표 마지막 질문 슬라이드에서 청중이 돌아가서 바로 실습할 수 있도록 세 가지 코스를 안내합니다.

1. **30분 핵심 체험 (입문)**: `python3 tools/run_checks.py 01-migration 02-config 03-standalone 04-skills 05-mcp 07-plugin` 실행 후 [0장 마이그레이션](guide/00-v1-to-v2-migration.md) 읽기.
2. **반나절 실무 적용 (팀 리드)**: [1장 설정·서비스](guide/01-service-and-config.md) + [2장 스킬](guide/02-skills.md) + [3장 MCP](guide/03-mcp.md)를 보며 팀 저장소에 `opencode.jsonc`, `.agents/skills/`, Code Mode MCP 1개 붙이기.
3. **1일 팀 플랫폼 구축 (플랫폼 엔지니어)**: [4장 플러그인](guide/04-plugins.md)과 `V2-30`·`V2-31`·`V2-33`·`V2-34`를 참고해 `ctx.options` 가드, 출력 마스킹, `--worktree` PR 게이트, `stats --json` CI 텔레메트리까지 완성하기.

---

## 돌발 상황 즉석 대응

- **데모 중 `FakeLLM` 포트 충돌**: `check.py`는 OS 임시 포트(`port 0`)를 쓰므로 거의 충돌하지 않지만, 수동으로 `opencode serve --port 4096`을 띄워 둔 창이 남아 있다면 해당 터미널에서 `Ctrl+C`로 종료하세요.
- **실제 모델 라이브 질문이 멈춤**: `Ctrl+C` 후 `opencode --standalone --print-logs --log-level error run --auto "안녕"`으로 오류 확인. 무료 모델 한도(`Free usage limit reached`)나 네트워크 지연이면 즉시 `python3 tools/run_checks.py <예제>` 결정적 검증이나 각 예제 README의 "기대 결과" 화면으로 전환합니다.
- **데모 폴더에 임시 파일이 남았을 때**: 모든 `check.py`는 임시 샌드박스를 쓰거나 종료 시 자동 정리합니다. 수동 실습 후 잔여 파일이 생기면 `git status`로 확인 후 정리하세요.

---

## 예상 까다로운 청중 Q&A 10선 (실증 답변)

1. **Q. v1 플러그인 파일을 v2에 그대로 두면 에러가 나면서 멈추나요?**
   **A.** 아니요, 그게 가장 위험한 지점입니다. `opencode run`은 종료 코드 `0`으로 계속 진행하며 `--print-logs --log-level warn`에서만 `PluginModule.LoadError (Missing key at ["default"])` 경고를 남기고 **조용히 fail-open** 됩니다([V2-31](../../examples/opencode-v2/31-plugin-v1-to-v2-porting/)). 반드시 기동 마커 로그와 CI 검증을 붙이세요.

2. **Q. MCP Code Mode(`execute`) 안에서 모델이 JS로 도구를 부르면 보안 플러그인이나 `permissions`가 우회되지 않나요?**
   **A.** 우회되지 않습니다. `permissions` `deny`는 Code Mode 내부 `search()`와 실행 모두에서 `Unknown tool`로 차단되며([V2-24](../../examples/opencode-v2/24-mcp-resources-prompts-and-direct/)), 플러그인 `execute.before`/`after`와 `permission.evaluate`도 안쪽 개별 MCP 도구마다 `codemode: true` 플래그와 함께 모두 발화합니다([V2-10](../../examples/opencode-v2/10-combined-team-platform/), [V2-33](../../examples/opencode-v2/33-combined-incident-response/)).

3. **Q. 폐쇄망(인터넷 차단)에서도 v1처럼 플러그인 때문에 70초씩 멈추나요?**
   **A.** 완전히 사라졌습니다. v2는 `@opencode/plugin`이 바이너리에 내장되어 npm 설치를 시도하지 않으므로 폐쇄망에서도 1~2초 안에 기동합니다.

4. **Q. 스킬 프론트매터에 `disable-model-invocation: true`를 넣으면 보안상 안전하게 막히나요?**
   **A.** 아닙니다. v2.6.7에서는 `<available_skills>` 목록에서만 숨기는 소프트 숨김(`autoinvoke: false`)일 뿐, 모델이 ID를 알고 `skill({ id })`를 직접 호출하면 그대로 로드됩니다([V2-21](../../examples/opencode-v2/21-skill-description-and-permissions/)). 강제 차단은 `permissions` `deny` 또는 `policies` `skill.use: deny`를 써야 합니다.

5. **Q. `OPENCODE_CONFIG` 환경 변수로 회사 보안 정책을 강제할 수 있나요?**
   **A.** `OPENCODE_CONFIG`는 5계층 중 **2위**로 프로젝트 설정보다 약해 프로젝트가 덮어쓸 수 있습니다([V2-15](../../examples/opencode-v2/15-config-variables-and-precedence/)). 강제 정책은 시스템 Managed 경로(`/etc/opencode/opencode.json`) 또는 CI 환경 변수 최상위 계층인 **`OPENCODE_CONFIG_CONTENT`**를 사용해야 합니다.

6. **Q. `--worktree`로 실행한 세션에서 플러그인이 `ctx.vcs.base()`를 부르니 에러가 납니다.**
   **A.** v2.6.7의 `--worktree`는 **detached HEAD**로 체크아웃되기 때문에 `ctx.vcs.base()`가 `Vcs.DiffError: Choose a review base`를 던집니다([V2-34](../../examples/opencode-v2/34-combined-pr-gate-worktree/)). `ctx.vcs.status()`와 `ctx.vcs.diff({ mode: "working" })`을 사용하세요.

7. **Q. `opencode mcp list --standalone`을 쳤는데 설정한 MCP 서버가 하나도 안 나옵니다.**
   **A.** v2.6.7은 프로젝트 MCP 서버를 첫 세션 턴 시점까지 지연 연결(lazy-connect)합니다([V2-25](../../examples/opencode-v2/25-mcp-pitfalls-and-recovery/)). 공유 서비스나 `opencode serve`에서 세션을 1회 실행한 뒤 `mcp list`를 보거나, 설정 등록 여부 자체는 `opencode --standalone debug config`로 확인하세요.

8. **Q. `ctx.session.instructions.entry`를 재개 세션(`--session`)에서 수정했는데 왜 시스템 프롬프트에 바로 안 바뀌나요?**
   **A.** 프롬프트 캐시 히트율을 지키기 위해 이미 시작된 세션의 `<context>` 접두사는 첫 스냅샷을 유지합니다(새 세션부터 변경 반영). 매 턴 즉시 반영되어야 하는 실시간 상태는 `ctx.session.hook("context")`에서 `ev.system.push({ type: "text", text })`로 넣으세요([V2-29](../../examples/opencode-v2/29-plugin-session-instructions-and-compaction/)).

9. **Q. `opencode serve`를 팀 내부 서버로 띄워도 보안상 괜찮나요?**
   **A.** 기본으로 HTTP Basic Auth(`opencode:<password>`)가 강제되어 비인증 요청은 401로 차단됩니다([V2-16](../../examples/opencode-v2/16-serve-and-http-api/)). 단, 평문 HTTP이므로 반드시 `127.0.0.1`에 바인딩하고 앞단에 TLS(HTTPS) 리버스 프록시와 강력한 `OPENCODE_SERVER_PASSWORD`를 두어야 합니다.

10. **Q. 기존 v1 팀 저장소를 v2로 옮기는 데 시간이 얼마나 걸리나요?**
    **A.** 스킬과 설정(`permission`, `mcp`)은 대부분 그대로 동작하거나 자동 정규화되므로 1시간 이내에 1·2단계가 끝납니다. 실제 공수는 플러그인 재작성(`Plugin.define`, `shell`, `path`, `shell.create.before`, `ev.result.content[].text`)에 집중되며, 보통 플러그인 3~5개 기준 반나절이면 테스트까지 완료됩니다([0. 마이그레이션 가이드](guide/00-v1-to-v2-migration.md)).
