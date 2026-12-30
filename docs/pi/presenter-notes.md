# pi 발표 준비 메모 (`1.11.0`)

발표자가 세미나 전날과 당일에 한 번씩 읽고 그대로 따라 하는 운영 매뉴얼입니다.
**60분 핵심 트랙(질문 5분 포함, 슬라이드 `S` 짧은 버전)**과 **120분 심화 워크숍 트랙(34개 예제 전체 커버)** 두 가지 시간표와 라이브 데모 큐, 폴백 명령, 그리고 예상 Q&A 13선을 모두 담았습니다.

가이드 본문: [docs/pi/guide/](guide/) · 전체 34개 예제 목록: [examples/pi/README.md](../../examples/pi/README.md)

---

## 전날: 데모 환경 점검 체크리스트

1. **Pi 버전 고정 확인**
   ```bash
   pi --version
   ```
   정확히 **`1.11.0`**인지 확인합니다.

2. **필수 도구 확인**
   - `pi` (`1.11.0`), `python3` (`3.10+`), `git` (`PI-27`), `node` (`PI-28` 200+ 케이스 `node --test`).
   - 모든 자동 검증은 `PiSandbox`(`PI_CODING_AGENT_DIR` 임시 폴더 + `PI_OFFLINE=1` + 임시 세션)와 로컬 `FakeLLM`을 사용하므로 발표자 개인 `~/.pi/agent/` 설정·`trust.json`·세션 기록을 전혀 건드리지 않습니다.

3. **34개 전체 예제 자동 검증 (약 1~2분, 모델 한도 · 인터넷 불필요)**
   ```bash
   python3 tools/run_checks.py pi
   ```
   `PI-01`~`PI-34` 34개 예제가 모두 `OK`로 통과해야 합니다. Pi는 공유 데몬이나 npm 의존성 설치 대기가 없어 34개 전체도 매우 빠르게 완료됩니다.

4. **핵심 라이브 데모 7선 사전 리허설**
   발표 중 직접 실행할 명령들이 1~3초 안에 깔끔히 출력되는지 전날 미리 확인합니다.
   - `PI-01` & `PI-17` (기본 4도구 + Project Trust 매트릭스)
   - `PI-04` & `PI-18` (`.agents/skills/` + `disable-model-invocation` + 도메인 스킬 팩)
   - `PI-05` & `PI-22` (4종 `exposure` + 16도구 **52.5% 절감** + `store()` 롤백)
   - `PI-07` & `PI-28` (`.env` 차단 + 9대 위험 명령 200+ `node --test`)
   - `PI-16` (Virtual Model 라우터 `router/smart` + `router/phased`)
   - `PI-31` & `PI-32` (양방향 RPC + DIY 병렬 서브에이전트 워커 풀)
   - `PI-34` (7계층 프로덕션 장애 대응·CI 캡스톤 + 단일 HTML 보고서)

---

## 당일: 화면 · 터미널 탭 배치

- **발표 슬라이드 열기**: 로컬 웹 서버로 띄워 오프라인 안전망을 확보합니다.
  ```bash
  cd slides && python3 -m http.server 8000
  ```
  브라우저에서 `http://127.0.0.1:8000/pi/`(또는 포털 `http://127.0.0.1:8000/`)를 열고 **`F`** 키로 전체 화면 전환합니다.
- **발표자 창 (`P`)**: 노트북 화면에 발표자 창(메모 · 다음 슬라이드 · 경과 시계), 프로젝터에 슬라이드 창을 배치합니다.
- **터미널 설정**: 글자 크기 **20pt 이상**, 고대비 어두운 테마, 짧은 프롬프트, 방해 금지 모드.

### 권장 터미널 탭 5개 사전 배치

| 탭 | 위치 | 대기 명령 |
|---|---|---|
| **탭 1 (슬라이드 서버)** | `slides/` | `python3 -m http.server 8000` |
| **탭 2 (1·2장 철학·설정·신뢰)** | 레포 루트 | `python3 tools/run_checks.py 01-settings-and-trust 17-project-trust-boundary-matrix` |
| **탭 3 (3·4장 스킬·MCP·Codemode)** | 레포 루트 | `python3 tools/run_checks.py 04-skills-and-manual 22-codemode-discovery-and-limits` |
| **탭 4 (5장 확장·테스트·패키지)** | 레포 루트 | `python3 tools/run_checks.py 07-extension-tool-guard 28-extension-danger-rules-and-testing 30-package-install` |
| **탭 5 (6장 RPC·워커·캡스톤·Q&A)** | 레포 루트 | `python3 tools/run_checks.py 31-rpc-bidirectional 32-diy-subagent 34-combined-incident` |

### 슬라이드 단축키 치트시트

| 키 | 동작 |
|---|---|
| **`S`** | **60분 짧은 버전 토글** (발표 전 상태 확인! `data-optional` 심화 슬라이드 자동 스킵) |
| **`P`** | 발표자 창 열기 (메모 · 다음 슬라이드 · 경과 타이머) |
| **`O`** | 전체 슬라이드 개요(Overview) 보기 |
| **`N`** | 현재 화면 하단에 발표 메모 토글 |
| **`F`** | 전체 화면 토글 · **`H`**: 세미나 메인 포털로 복귀 |
| **숫자 + `Enter`** | 특정 슬라이드 번호로 즉시 점프 (`S` 모드에서도 심화·부록 장표 즉시 열람 가능) |

### 발표 10분 전 최종 5점 점검

- [ ] `S`(60분 모드) 또는 전체 모드(120분) 설정 확인 + `P` 발표자 창 타이머 `00:00` 초기화.
- [ ] 터미널 폰트 20pt+ 가독성 및 불필요한 개인 알림 차단 확인.
- [ ] 이전 수동 실습에서 띄워 둔 로컬 HTTP MCP 서버 프로세스나 잔여 포트 없음 확인.
- [ ] 오프라인 상태에서 `http://127.0.0.1:8000/pi/` 및 `python3 tools/run_checks.py 01-settings-and-trust` 1회 동작 확인.
- [ ] 비상 폴백용으로 에디터에 `examples/pi/README.md`와 핵심 예제 `README.md` 탭 열어 두기.

---

## 시간 배분표: 60분 핵심 트랙 vs 120분 심화 워크숍

### Track A: 60분 핵심 발표 (`S` 짧은 버전 + Q&A 5분)

| 장 | 시간 | 누적 | 핵심 메시지 | 라이브 데모 |
|---|---|---|---|---|
| **1. Minimal Core 철학 & 트리 세션** | 6분 | 06분 | 기본 4도구(2.9 KB), 데몬·서브에이전트 없는 코어, 트리형 JSONL + `--fork`/`--export` | (슬라이드 + `PI-14` 요약) |
| **2. 설정·모델·Virtual Model·Trust** | 9분 | 15분 | `defaultTools` 델타, `APPEND_SYSTEM.md` 대체 함정, `registerVirtualModel`, 8리소스 Trust 경계(`AGENTS.md` 주의!) | **`PI-01`** + **`PI-17`** |
| **3. 프롬프트 템플릿 & 도메인 스킬** | 7분 | 22분 | `.pi/prompts/*.md` 슬라이스, `registerFlag` boolean 함정, `.agents/skills/` 공용화 & `disable-model-invocation` | **`PI-04`** + **`PI-18`** |
| **4. MCP 4종 Exposure & QuickJS Codemode** | 12분 | 34분 | `codemode`/`deferred`/`direct`/`hidden`, **16도구 52.5% 절감**, `Promise.all` 조인, `store()` 롤백, `parentToolCallId` | **`PI-22`** (또는 `PI-05`+`PI-06`) |
| **5. TypeScript Extensions & Pi Packages** | 12분 | 46분 | 호스트 `typebox`, `tool_call`/`tool_result` 재귀 마스킹(`structuredContent`), 내장 `read` 교체, 200+ 단위 테스트, `!pattern` 필터 | **`PI-07`** + **`PI-28`** |
| **6. 양방향 RPC · DIY 서브에이전트 · 캡스톤** | 9분 | 55분 | `--mode rpc` `steer`/`agent_settled`, 160줄 DIY 병렬 워커(`PI-32`), 3방식 비교(`PI-33`), 7계층 캡스톤(`PI-34`) | **`PI-32`** + **`PI-34`** |
| **7. 청중 Q&A** | 5분 | 60분 | 부록 치트시트·트러블슈팅 사전 + 질문별 심화 데모 즉석 시연 | (질문별 선택 실행) |

### Track B: 120분 풀 심화 워크숍 (실습 포함)

| 세션 | 시간 | 다루는 가이드 & 예제 전체 | 실습 포인트 |
|---|---|---|---|
| **Part 1: 아키텍처·설정·신뢰·라우팅** | 25분 | [0장](guide/00-philosophy-and-architecture.md) · [1장](guide/01-settings-models-and-trust.md) (`PI-01`, `PI-02`, `PI-14`~`PI-17`) | `--no-approve --no-context-files` 비교, `router/smart` & `router/phased` 실측 |
| **Part 2: 프롬프트·`@file`·도메인 스킬** | 20분 | [2장](guide/02-prompts-and-skills.md) (`PI-03`, `PI-04`, `PI-18`, `PI-19`) | `scan_secrets.py` 단독 실행, `--strict-audit --` 함정 재현 |
| **Part 3: MCP & QuickJS Codemode 심층** | 25분 | [3장](guide/03-mcp-and-codemode.md) (`PI-05`, `PI-06`, `PI-13`, `PI-20`~`PI-23`) | HTTP 404 재초기화(`PI-20`), SQLite+CLI 1턴 조인(`PI-21`), 52.5% 절감(`PI-22`), 장애 격리(`PI-23`) |
| **휴식** | 10분 | — | — |
| **Part 4: Extensions · TUI · Packages** | 25분 | [4장](guide/04-extensions-and-packages.md) (`PI-07`~`PI-09`, `PI-11`, `PI-12`, `PI-24`~`PI-30`) | `read` 경로 감옥(`PI-25`), 비파괴 프루닝(`PI-26`), `pi.events`(`PI-27`), `node --test`(`PI-28`), `pi install/remove`(`PI-30`) |
| **Part 5: RPC · DIY 워커 · 7계층 캡스톤 · Q&A** | 15분 | [5장](guide/05-automation-and-troubleshooting.md) (`PI-10`, `PI-29`, `PI-31`~`PI-34`) | 양방향 `steer`(`PI-31`), DIY 워커(`PI-32`), 3방식 비교(`PI-33`), 7계층 캡스톤(`PI-34`) |

### 60분 발표 시간이 밀릴 때 비상 컷 순서 (위에서부터 적용)

1. **1순위 (3분 절약)**: 3장 `PI-04`/`PI-18` 터미널 데모를 생략하고 슬라이드의 점진적 공개 3단계와 `disable-model-invocation` 표로 설명.
2. **2순위 (3분 절약)**: 2장에서 `PI-01` 실행을 생략하고 `PI-17` 8개 리소스 매트릭스 결과만 실행해 강조.
3. **3순위 (3분 절약)**: 5장에서 `PI-07` 실행을 빼고 `PI-28`(`node --test` 200+ 케이스 + `enforce`/`audit`)만 실행.
4. **4순위 (3분 절약)**: 6장에서 `PI-32` 터미널 실행은 생략하고 코드 20줄(`getPiInvocation` + `--no-approve --tools read,grep,find,ls`)만 짚은 뒤 `PI-34` 7계층 캡스톤으로 직행.

> **절대 빼지 말아야 할 하이라이트 2개**: **`PI-22`(16개 MCP 도구 52.5% 스키마 절감 + `store()` 롤백)**와 **`PI-34`(7계층 통합 + QuickJS 내부 `parentToolCallId` 재귀 시크릿 마스킹 + 원문 0건 HTML 보고서)**는 Pi의 가치 제안을 한눈에 증명하므로 끝까지 유지하세요.

---

## 데모 실행 명령어 치트시트 (핵심 7선 + 심화 7선)

### 핵심 데모 7선 (60분 본 발표용)

```bash
# [데모 1] PI-01 & PI-17: 기본 4도구 + 8개 리소스 Project Trust 경계 매트릭스 (2장)
python3 tools/run_checks.py 01-settings-and-trust 17-project-trust-boundary-matrix

# [데모 2] PI-04 & PI-18: .agents/skills 공용화, disable-model-invocation, 도메인 스킬 팩 (3장)
python3 tools/run_checks.py 04-skills-and-manual 18-skill-domain-pack-and-scripts

# [데모 3] PI-22: 16개 MCP 도구 52.5% 스키마 절감 실측 + store() 트랜잭션 롤백 (4장)
python3 tools/run_checks.py 22-codemode-discovery-and-limits

# [데모 4] PI-07 & PI-28: .env 차단 + 9대 위험 명령 200+ node --test + audit/enforce (5장)
node --test examples/pi/28-extension-danger-rules-and-testing/tests/rules.test.mjs
python3 tools/run_checks.py 07-extension-tool-guard 28-extension-danger-rules-and-testing

# [데모 5] PI-30: Pi Package install -> !pattern 글롭 필터링 -> remove 수명주기 (5장)
python3 tools/run_checks.py 30-package-install-lifecycle-and-filtering

# [데모 6] PI-32: 160줄 DIY 읽기 전용 병렬 서브에이전트 워커 풀 (6장)
python3 tools/run_checks.py 32-diy-subagent-worker-pool

# [데모 7] PI-34: 최종 7계층 장애 대응·CI 캡스톤 + 원문 시크릿 0건 HTML 리포트 (6장)
python3 tools/run_checks.py 34-combined-incident-and-ci-platform
```

### 심화 · Q&A 대응 데모 7선 (120분 워크숍 또는 청중 질문 시 즉석 실행)

```bash
# [심화 A] PI-14: 트리형 JSONL 세션 생성 -> --fork 원본 보존 분기 -> --export 단일 HTML
python3 tools/run_checks.py 14-session-tree-fork-export

# [심화 B] PI-15 & PI-16: APPEND_SYSTEM.md 대체 함정 + Virtual Model(router/smart & router/phased)
python3 tools/run_checks.py 15-settings-precedence-and-shell 16-virtual-model-router

# [심화 C] PI-19: 중첩 프롬프트 폴더 + @file 첨부 엣지 케이스 + boolean registerFlag 파싱 함정
python3 tools/run_checks.py 19-prompt-templates-and-at-files

# [심화 D] PI-20 & PI-21: Streamable HTTP 404 재초기화 + SQLite/CLI 듀얼 MCP 1턴 Promise.all 조인
python3 tools/run_checks.py 20-mcp-http-and-cli-lifecycle 21-mcp-sqlite-and-cli-wrapper-codemode

# [심화 E] PI-23 & PI-24: MCP 장애 격리(고장 3종 속 정상 생존) + setActiveTools/MCP 런타임 핫스왑
python3 tools/run_checks.py 23-mcp-pitfalls-and-recovery 24-extension-dynamic-tools-and-mcp

# [심화 F] PI-25 & PI-26: 내장 read 경로 감옥 오버라이드 + context 비파괴 프루닝 & 커스텀 컴팩션
python3 tools/run_checks.py 25-extension-builtin-tool-override 26-extension-compaction-and-context-hook

# [심화 G] PI-29 & PI-31 & PI-33: RPC UI 왕복 + 양방향 steer/agent_settled + 3방식 정량 비교
python3 tools/run_checks.py 29-tui-themes-keybindings-and-rpc-ui 31-rpc-bidirectional-control-and-steer 33-combined-three-ways-comparison
```

---

## 장별 핵심 토킹 포인트 & 라이브 데모 1분 나레이션 큐

| 장 / 데모 | 실행 명령 | 화면에서 가리킬 핵심 출력 | 청중에게 던질 한 마디 |
|---|---|---|---|
| **1장 · `PI-14`** | `python3 tools/run_checks.py 14-session-tree` | `--fork` 후 원본 줄 수 불변 + 단일 HTML 생성 | "세션이 SQLite가 아니라 `id`/`parentId` 트리 JSONL이라 포크·되감기·HTML 공유가 기본입니다." |
| **2장 · `PI-01`/`PI-17`** | `python3 tools/run_checks.py 01-settings 17-project-trust` | `--no-approve`에서 `.pi/*` 7종 전부 차단 + `AGENTS.md`는 로드됨! | "낯선 레포 정찰은 `--no-approve`만으로 부족합니다. 프롬프트 인젝션 막으려면 `--no-context-files`까지!" |
| **2장 · `PI-16`** | `python3 tools/run_checks.py 16-virtual-model` | `model_change=router/smart` vs 실제 HTTP `body["model"]=fast/deep` | "클라이언트는 가상 모델 1개만 고르고, 확장 코드가 의도·단계·프롬프트 캐시까지 계산해 라우팅합니다." |
| **3장 · `PI-04`/`PI-18`** | `python3 tools/run_checks.py 04-skills 18-skill-domain` | `deploy-check` 자동 목록 제외 + `scan_secrets.py` `FAK***(29 chars)` | "`.agents/skills/`에 두면 Pi·OpenCode·OMP가 공유하고, 세고 스캔하는 일은 Python 스크립트에 맡깁니다." |
| **4장 · `PI-21`/`PI-22`** | `python3 tools/run_checks.py 21-mcp-sqlite 22-codemode` | `11,437 B → 5,437 B (-52.5%)` + 실패 스크립트 `store()` 롤백 | "16개 도구만 붙여도 스키마가 반 토막 나고, 100개가 되어도 5.4 KB 상수로 고정됩니다." |
| **4장 · `PI-20`/`PI-23`** | `python3 tools/run_checks.py 20-mcp-http 23-mcp-pitfalls` | `boot_id 1→2` HTTP 404 자동 복구 + 고장 3종 속 정상 서버 생존 | "HTTP MCP는 재기동 시 404만 제대로 주면 세션이 안 끊기고, 깨진 서버가 섞여도 정상 서버는 격리됩니다." |
| **5장 · `PI-07`/`PI-28`** | `python3 tools/run_checks.py 07-extension-tool 28-extension-danger` | `node --test` 200+ 케이스 1초 안에 통과 + `--guard-mode audit/enforce` | "보안 가드를 순수 ESM 규칙으로 빼면 모델 없이 1초 안에 200개 넘는 회귀 테스트를 CI에 박을 수 있습니다." |
| **5장 · `PI-25`/`PI-26`** | `python3 tools/run_checks.py 25-extension-builtin 26-extension-compaction` | `read` 심볼릭 링크 탈출 차단 + `[PRUNED-TOOL-RESULT]` 비파괴 압축 | "내장 `read`조차 `registerTool({ name: 'read' })`로 경로 감옥·절단·감사 헤더 버전으로 갈아 끼웁니다." |
| **5장 · `PI-30`** | `python3 tools/run_checks.py 30-package-install` | `pi install -l` → `!extensions/deprecated.ts` 제외 → `pi remove -l` | "팀 키트를 npm 패키지로 배포하되 소비 레포에서는 글롭 `!pattern`으로 낡은 확장만 쏙 빼고 씁니다." |
| **6장 · `PI-31`/`PI-32`** | `python3 tools/run_checks.py 31-rpc 32-diy-subagent` | `tool_execution_start` 중 `steer` 주입 / `delegate_workers` 병렬 2워커 | "코어에 서브에이전트가 없는 게 단점이 아니라 장점입니다. 160줄로 팀 규격에 딱 맞는 워커 풀을 짭니다." |
| **6장 · `PI-33`/`PI-34`** | `python3 tools/run_checks.py 33-combined 34-combined` | `2,956 B / 3,369 B / 4,767 B` + `parentToolCallId` 재귀 마스킹 + HTML 0건 유출 | "7계층이 하나로 맞물리면 QuickJS 안쪽 MCP 트레이스의 시크릿까지 단 1바이트도 밖으로 못 나갑니다." |

### 장별 발표 스크립트 가이드 (오프닝 · 강조할 함정 · 전환 멘트)

1. **1장 (Minimal Core 철학)**: "기본 도구가 12개도 30개도 아닌 **딱 4개(2.9 KB)**입니다"로 시작 → 데몬·서브에이전트를 코어에서 뺀 이유와 트리형 JSONL(`--fork` 원본 불변, `--export` 단일 HTML) 강조 → "그럼 이 작은 코어에 팀 설정과 보안을 어떻게 얹을까요?"로 2장 전환.
2. **2장 (설정 · 가상 모델 · Trust)**: `defaultTools` 델타(`+grep,-write`)와 `shellCommandPrefix` 교체 규칙 설명 → **함정 3종**(`--append-system-prompt`가 `APPEND_SYSTEM.md`를 교체, `AGENTS.md`는 `--no-approve`에서도 로드됨, `thinkingLevels`에서 `"medium"` 누락 시 `"high"` 상향 클램핑)을 짚어 신뢰 확보 → "매번 같은 지시를 치지 않는 법"으로 3장 전환.
3. **3장 (프롬프트 · `@file` · 스킬)**: 코드 0줄 `/명령`과 `.agents/skills/` 3대 하네스 공용화 강조 → **함정 2종**(boolean `registerFlag` 뒤 `--` 구분자 필수, `@file` + `/템플릿` 비확장)과 결정적 `scripts/`(마스킹 + 종료 코드 계약) 시연 → "외부 DB와 사내 API를 붙일 때 컨텍스트가 터지지 않으려면?"으로 4장 전환.
4. **4장 (MCP · QuickJS Codemode)**: 4종 `exposure` 표와 **16도구 11,437 B → 5,437 B (-52.5%)** 실측치로 임팩트 극대화 → `Promise.all` 듀얼 MCP 1턴 조인, `store()` 실패 롤백, `ALL_TOOLS` 첫 턴 대신 `await api()`, `// @options` 1번 줄 제약 짚기 → "모델 판단과 무관하게 강제하는 코드 계층"으로 5장 전환.
5. **5장 (Extensions · TUI · Packages)**: 호스트 `"typebox"` 규칙(npm 설치 0초) + `tool_call`/`tool_result`(`structuredContent` 보존!) + 내장 `read` 경로 감옥 교체 + 200+ 케이스 `node --test` + 패키지 `!pattern` 글롭 필터링 강조 → "이제 이 모든 것을 CI·IDE·멀티 워커에 엮어 보겠습니다"로 6장 전환.
6. **6장 (RPC · DIY 워커 · 7계층 캡스톤)**: `--mode rpc`의 `agent_settled` & `steer` + 160줄 DIY 병렬 워커(`getPiInvocation` Bun 가상 경로 주의) + `PI-33` 3방식 비교 + `PI-34` 7계층 캡스톤으로 전체 그림 완결.

---

## 세미나 직후 청중에게 안내할 자습 로드맵

발표 마지막 장표에서 청중이 업무에 돌아가 바로 실습할 수 있도록 3단계 코스를 제시합니다.

1. **30분 핵심 체험 (입문)**: `python3 tools/run_checks.py 01-settings 04-skills 05-mcp 06-codemode 07-extension 14-session` 실행 후 [0장 철학·아키텍처](guide/00-philosophy-and-architecture.md)와 [1장 설정·신뢰](guide/01-settings-models-and-trust.md) 정독.
2. **반나절 팀 도입 (팀 리드)**: [2장 프롬프트·스킬](guide/02-prompts-and-skills.md) + [3장 MCP·Codemode](guide/03-mcp-and-codemode.md)를 보며 저장소에 `.pi/settings.json`, `.agents/skills/`, 읽기 전용 `codemode` MCP 서버 1개 연결.
3. **1일 팀 플랫폼 구축 (플랫폼 엔지니어)**: [4장 확장·패키지](guide/04-extensions-and-packages.md) + [5장 자동화·해결](guide/05-automation-and-troubleshooting.md)과 `PI-16`·`PI-25`·`PI-28`·`PI-30`·`PI-32`·`PI-34`를 참고해 전역 보안 가드, 가상 모델 라우터, Pi Package 배포, RPC/CI 파이프라인까지 완성.

---

## 돌발 상황 폴백 명령 및 복구 전략

- **단일 예제만 빠르게 재실행**: `python3 examples/pi/<폴더>/check.py` (가장 빠르고 로그 전체가 즉시 보임).
- **실제 LLM 라이브 질의가 느리거나 API 한도 초과**: 즉시 `Ctrl+C`로 중단하고 동일한 개념의 결정적 `check.py`(오프라인 `FakeLLM`)로 전환합니다.
- **수동 실습 중 프로젝트 폴더가 수정됨**: `git status` 및 `git checkout -- examples/pi/`로 원복(단, `check.py`는 모두 임시 `PiSandbox`에서 동작해 저장소를 건드리지 않음).
- **터미널 폰트나 네트워크 장애**: 에디터에 미리 열어 둔 `examples/pi/<예제>/README.md`의 "아키텍처"·"기대 결과" 섹션을 보여 주며 설명합니다.

---

## 예상 까다로운 청중 Q&A 13선 (실증 답변)

1. **Q. Pi vs OpenCode v2 vs Oh My Pi(omp), 우리 팀은 셋 중 무엇을 골라야 하나요?**
   **A.** 중앙 공유 서버·선언적 5계층 정책 엔진이 핵심이면 **OpenCode v2**, 기본 4도구의 극단적 경량성·트리형 JSONL·코드 기반 100% 제어(가상 모델·내장 도구 교체·RPC/SDK 임베딩)가 중요하면 **Pi**, Pi 기반 위에 LSP·TTSR·서브에이전트 등 배터리 포함 UX를 바로 쓰고 싶으면 **omp**가 맞습니다. 다행히 `.agents/skills/`와 표준 MCP는 셋이 공유할 수 있습니다.

2. **Q. 왜 Pi는 코어에 서브에이전트나 플랜 모드를 안 넣었나요? 실무에서 불편하지 않나요?**
   **A.** 오히려 팀마다 격리 규칙(허용 도구, 재귀 금지, 취소 전파, 결과 JSON 스키마)이 달라 코어 내장 추상화가 족쇄가 되는 경우가 많습니다. Pi에서는 160줄짜리 확장(`PI-32`)으로 읽기 전용 병렬 워커를, `pi.setActiveTools()`(`PI-24`)와 `registerVirtualModel`(`PI-16`)로 팀 맞춤형 플랜/실행 모드를 정확히 조립해 Pi Package로 배포합니다.

3. **Q. QuickJS `codemode` 안에서 모델이 악성 JS를 짜거나 파일·네트워크에 직접 접근하면 어떻게 되나요?**
   **A.** 불가능합니다. QuickJS VM은 **메모리 256 MB 상한**, Node API·파일시스템·네트워크·타이머 없음, 동시 워커 기본 2개, 중첩 `codemode` 금지로 샌드박스화되어 있습니다(`PI-22`). 또한 `codemode` 안에서 부르는 모든 MCP 도구 호출은 `parentToolCallId`를 달고 `tool_call` 차단 및 `tool_result` 마스킹 파이프라인을 그대로 통과합니다(`PI-13`, `PI-34`).

4. **Q. CI 파이프라인에서 매번 Project Trust 확인창이 뜨면 자동화가 막히지 않나요?**
   **A.** 비대화형 모드(`-p`, `--mode json`, `--mode rpc`)에서는 프롬프트가 뜨지 않고 기본 비승인(안전 폴백)으로 동작합니다. 신뢰하는 자체 저장소 CI에서는 명령에 **`--approve`**를 명시하면 되고, 반대로 외부 PR 정찰 CI에서는 **`--no-approve --no-context-files --tools read,grep,find,ls`**로 완전 잠금 실행합니다(`PI-17`).

5. **Q. Extension에서 `@sinclair/typebox`를 import했더니 오류가 나거나 경고가 뜹니다.**
   **A.** `pi 1.11.0`의 호스트 제공 패키지 이름은 `@sinclair/typebox`가 아니라 **`typebox`**입니다(`import { Type } from "typebox"`). Pi Package의 `package.json`에서도 `@earendil-works/pi-coding-agent`와 `typebox`는 반드시 `dependencies`가 아닌 **`peerDependencies: "*"`**로 선언해야 합니다(`PI-08`, `PI-09`, `PI-30`).

6. **Q. `pi.registerFlag`로 만든 boolean 옵션 뒤에 프롬프트를 적었더니 응답 없이 끝나 버립니다.**
   **A.** Pi가 확장을 로드하기 전에 1차 CLI 파싱을 수행해, boolean 플래그 뒤의 프롬프트를 문자열 값으로 삼켜 버리는 실측 함정입니다(`PI-19`). 반드시 **`--strict-audit -- "프롬프트"`** 또는 **`--strict-audit=true "프롬프트"`**를 쓰고, `pi.getFlag()`는 팩토리 본문이 아니라 `session_start`/`before_agent_start` 핸들러에서 읽으세요.

7. **Q. `--append-system-prompt`를 썼더니 프로젝트 `.pi/APPEND_SYSTEM.md` 지침이 사라졌습니다.**
   **A.** `pi 1.11.0`에서 `--append-system-prompt`는 파일에 덧붙이는 것이 아니라 `APPEND_SYSTEM.md`를 **대체**합니다(`PI-15`). 상시 팀 지침은 누적 결합되는 `AGENTS.md`에 두거나, CLI에서 `--append-system-prompt .pi/APPEND_SYSTEM.md --append-system-prompt "추가 지시"`처럼 복수 지정하세요.

8. **Q. `tool_result` 훅으로 시크릿을 마스킹했는데 `codemode` 스크립트가 결과 필드를 못 읽습니다.**
   **A.** `tool_result`에서 `{ content }`만 반환하고 `structuredContent`를 빠뜨리면 기존 `structuredContent`가 드롭됩니다(`PI-34`). `event.structuredContent !== undefined`일 때 `content`, `details`, `structuredContent` 3곳을 모두 재귀 마스킹해 함께 반환해야 합니다.

9. **Q. 원격 HTTP MCP 서버를 재배포하면 세션이 끊기나요?**
   **A.** 서버가 재기동 후 만료된 `Mcp-Session-Id`에 **HTTP `404`**를 반환하면 Pi가 자동으로 `initialize`를 다시 수행해 무중단 복구합니다(`PI-20`). 단, 요청 중간의 하드 TCP 리셋은 전송 오류로 처리되므로 롤링 배포 시 404 세션 만료 규약을 지키는 것이 핵심입니다.

10. **Q. `settings.json`에 `defaultProjectTrust: "always"`를 넣었는데 `pi mcp list --json`에서 프로젝트 서버가 무시됩니다.**
    **A.** `pi mcp list` CLI는 세션 설정의 `defaultProjectTrust`가 아니라 **`~/.pi/agent/trust.json`**에 기록된 신뢰 프로젝트 목록을 직접 참조합니다(`PI-20`). 대화형 `/trust`로 등록하거나 전역 `mcp.json`을 점검하세요.

11. **Q. 가상 모델 라우터를 만들었는데 사용자가 옵션을 안 줘도 자꾸 `high`로만 갑니다.**
    **A.** Pi 기본 thinking level이 `"medium"`이기 때문입니다. `thinkingLevels: ["low", "high"]`처럼 `"medium"`을 빼면 Pi가 `"medium"`을 `"high"`로 상향 클램핑합니다(`PI-16`). 반드시 `thinkingLevels: ["low", "medium", "high"]`로 선언하세요.

12. **Q. `.pi/settings.json` 패키지 필터에 `"extensions": ["extensions"]`를 넣었는데 확장이 하나도 안 뜹니다.**
    **A.** `package.json`의 `"pi"` 매니페스트는 디렉터리 경로를 허용하지만, `settings.json`의 객체 필터는 파일 경로 glob 매칭을 수행합니다(`PI-30`). 반드시 **`["extensions/*.ts", "!extensions/deprecated.ts"]`**처럼 glob 패턴으로 작성하세요.

13. **Q. 사내 폐쇄망(인터넷 차단)에서도 Pi와 확장이 정상 동작하나요?**
    **A.** 네. Pi는 단일 바이너리에 `@earendil-works/pi-coding-agent`와 `typebox`가 내장되어 npm 설치를 시도하지 않으며, `--offline`(`PI_OFFLINE=1`)과 사내 `models.json`(또는 `pi.registerProvider`)을 조합하면 완전 폐쇄망에서도 1초 이내로 기동합니다.
