# 4. Extension, 플러그인, 서브에이전트

이 문서는 **omp/19.8.11**의 동작을 코드로 바꾸는 세 가지 방법을 다룹니다. Extension으로 도구 호출을 가로채고 새 도구를 만드는 법, 플러그인으로 팀에 나눠 주는 법, 서브에이전트와 워크트리로 일을 나누고 격리하는 법입니다.
코드 블록은 예제 폴더의 파일에서 옮겼고, 길면 `…`로 줄였습니다. 예제가 확인하지 않은 내용은 "공식 문서 기준"이라고 밝힙니다.

관련 예제: [OMP-06 번들 에이전트 추출](../../../examples/omp/06-agents-unpack-custom/) · [OMP-08 도구 가드](../../../examples/omp/08-extension-tool-guard/) · [OMP-12 컨텍스트 주입·마스킹](../../../examples/omp/12-extension-context-and-redaction/) · [OMP-25 커스텀 도구·스키마](../../../examples/omp/25-extension-custom-tool-and-schemas/) · [OMP-26 `ctx` API](../../../examples/omp/26-extension-ctx-skills-and-context-api/) · [OMP-27 브랜치·포맷 가드](../../../examples/omp/27-extension-branch-format-and-events/) · [OMP-28 규칙 엔진·로딩 경계](../../../examples/omp/28-extension-danger-rules-and-testing/) · [OMP-30 병렬 서브에이전트](../../../examples/omp/30-subagents-task-parallel-and-custom/) · [OMP-31 워크트리·`gitGuard`](../../../examples/omp/31-worktree-isolation-and-git-guard/) · [OMP-32 플러그인](../../../examples/omp/32-plugin-dir-and-marketplace-layout/)

---

## Extension의 기본 구조와 실행 시점

Extension은 함수 하나를 기본으로 내보내는 TypeScript 파일입니다. OMP가 직접 불러오므로 빌드나 `npm install`이 필요 없습니다. 함수가 받는 `pi`가 ExtensionAPI이고, 훅·도구·명령을 여기에 등록합니다.

| 두는 곳 / 여는 방법 | 불러오는 시점 |
|---|---|
| `.omp/extensions/<이름>.ts` | 그 프로젝트에서 자동 |
| `.omp/extensions/<이름>/index.ts` | 자동. 같은 폴더의 보조 모듈은 따로 불러오지 않습니다 |
| `~/.omp/agent/extensions/` | 모든 프로젝트에서 자동 |
| `omp -e <파일>` | 이번 실행만 |

### 어떤 훅을 언제 쓰나

| 훅 | 시점 | 돌려줄 수 있는 것 | 예제 |
|---|---|---|---|
| `session_start` | 세션이 열린 직후 | 없음. 플래그 읽기와 상태 복원 | 25, 28 |
| `before_agent_start` | 사용자 입력 뒤, 모델을 부르기 전 | `systemPrompt` | 12, 34 |
| `context` | 모델 요청을 보내기 직전마다 | `messages` | 26 |
| `tool_call` | 도구 실행 전 | `block`, `reason`, `input` | 08, 27, 28 |
| `tool_result` | 도구 실행 후, 모델이 보기 전 | `content`, `details`, `isError` | 12, 27, 34 |

막아야 할 일은 `tool_call`에, 가려야 할 값은 `tool_result`에 둡니다. `tool_result`에서는 명령이 이미 실행된 뒤입니다.

---

## 도구 호출을 막고 기록하기 (`OMP-08`)

`.env` 읽기를 막고, 실행된 도구를 파일에 남기는 가드입니다.

```typescript
export default function ompGuardExtension(pi: any) {
  const auditPath = path.join(process.cwd(), "logs", "omp-audit.jsonl");
  const record = (entry: Record<string, unknown>) => {
    fs.mkdirSync(path.dirname(auditPath), { recursive: true });
    fs.appendFileSync(auditPath, JSON.stringify(entry) + "\n", "utf-8");
  };

  pi.on("tool_call", async (event: any) => {
    if (event.toolName === "read" && /\.env(?!\.example)/.test(String(event.input?.path || ""))) {
      record({ phase: "blocked", toolName: "read", target: event.input?.path });
      return { block: true, reason: "[omp-guard] .env 파일은 읽을 수 없습니다. .env.example을 사용하세요." };
    }
  });

  pi.on("tool_result", async (event: any) => {
    record({ phase: "executed", toolName: event.toolName, isError: Boolean(event.isError) });
  });
}
```

`reason`은 모델에게 그대로 전달됩니다. "안 됩니다"로 끝내지 말고 대신 할 일을 적으세요. 위 문구는 `.env.example`을 알려 줍니다.

> **함정 — 이 가드는 `read`만 봅니다**: `bash`로 `cat .env`를 실행하면 `toolName`이 `bash`라서 통과합니다. 같은 파일에 닿는 길을 모두 떠올려 보세요. OMP-34는 이 틈을 `bashInterceptor`로 메웁니다([5장](05-security-and-troubleshooting.md)).

---

## 컨텍스트 주입과 비밀값 가리기 (`OMP-12`)

```typescript
pi.on("before_agent_start", async (ev: any) => ({
  systemPrompt: [...ev.systemPrompt, `[OMP-RUNTIME-CTX] cluster=${process.env.OMP_DEMO_CLUSTER || "dev"}`],
}));

pi.on("tool_result", async (ev: any) => ({
  content: (ev.content || []).map((c: any) =>
    c?.type === "text" && typeof c.text === "string" ? { ...c, text: scrub(c.text) } : c
  ),
}));
```

첫 훅은 실행 환경 정보를 시스템 프롬프트 끝에 붙입니다. 둘째 훅은 도구 결과의 비밀값을 치환합니다. 예제는 원본 키와 JWT가 모델 요청 어디에도 없고, 평범한 로그 줄은 그대로 남는지 확인합니다.

> **함정 — `ev.systemPrompt`는 문자열 배열입니다**: 19.8.11은 시스템 프롬프트를 여러 조각의 배열로 넘깁니다(실험에서는 다섯 조각). `` `${ev.systemPrompt}\n…` ``처럼 템플릿 문자열에 넣으면 조각 사이에 쉼표가 끼면서 한 덩어리가 됩니다. 위 코드처럼 배열로 펼치고 뒤에 덧붙이세요. 기존 배열을 빼고 새 문구만 돌려주면 원래 시스템 프롬프트가 사라집니다.

> **함정 — `details`도 확인하세요**: 도구 결과에는 `content` 말고 `details`도 있습니다. OMP-12는 `content`만 가리지만, OMP-27과 OMP-34는 두 곳을 모두 재귀로 훑습니다. 실무에는 뒤쪽 방식을 쓰세요.

---

## 커스텀 도구, 플래그, 명령, 브랜치 상태 (`OMP-25`)

OMP-25는 조사 단계에서는 읽기 도구만, 구현 단계에서는 쓰기 도구까지 열어 주는 확장입니다.

### 입력 스키마: `pi.typebox`와 `pi.zod`

스키마는 도구가 받을 인자의 형식입니다. 두 라이브러리가 `pi`에 들어 있어 설치할 것이 없습니다. 익숙한 쪽을 쓰면 됩니다.

```typescript
const { Type } = pi.typebox;
const { z } = pi.zod;

pi.registerTool({
  name: "phase_transition",
  label: "Phase Transition",
  description: "Transition between read-only research phase and write-enabled implement phase, updating active tools mid-session.",
  parameters: z.object({
    phase: z.enum(["research", "implement"]),
    reason: z.string(),
    ticket: z.string(),
    notes: z.array(z.string()).optional(),
  }),
  async execute(_toolCallId: string, params: any) {
    …
    pi.appendEntry("workflow-phase", entry);
    const activeTools = await applyPhase(nextPhase);
    …
  },
});
```

### 플래그와 활성 도구

```typescript
pi.registerFlag("workflow-phase", {
  type: "string",
  default: "research",
  description: "Initial workflow phase (research or implement)",
});

async function applyPhase(phase: Phase): Promise<string[]> {
  currentPhase = phase;
  await pi.setActiveTools(toolsForPhase(phase));
  return pi.getActiveTools();
}
```

| API | 하는 일 | 주의할 점 |
|---|---|---|
| `pi.registerFlag` / `pi.getFlag` | `omp --workflow-phase implement` 같은 플래그를 추가 | 값은 `session_start` 이후 핸들러에서 읽습니다. 함수 본문에서는 기본값만 나옵니다 |
| `pi.registerCommand` | `/phase implement` 같은 명령을 추가 | 모델을 부르지 않고 바로 실행됩니다 |
| `pi.setActiveTools` | 모델이 쓸 수 있는 도구를 바꿈 | 다음 모델 요청부터 적용됩니다. `report_issue` 같은 내부 도구는 남을 수 있습니다 |
| `pi.appendEntry` | 세션 파일에 상태를 남김 | 모델에게 보내는 메시지가 아닙니다 |

> **함정 — 확장 플래그는 `omp --help`에 없습니다**: 도움말은 고정된 내용이라 확장이 추가한 플래그가 나오지 않습니다. 팀 README에 따로 적어 두세요.

### 상태는 세션 브랜치에서 복원한다

대화를 이어 갈 때 단계가 초기화되면 안 됩니다. 메모리 변수 대신 세션 기록에서 마지막 상태를 찾습니다.

```typescript
function readBranchTransitions(ctx: any): PhaseEntryData[] {
  const branch = ctx?.sessionManager?.getBranch?.() ?? [];
  return branch
    .filter((entry: any) => entry?.type === "custom" && entry?.customType === "workflow-phase" && entry?.data)
    .map((entry: any) => entry.data as PhaseEntryData);
}
```

`getBranch()`는 지금 대화 갈래의 기록만 돌려줍니다. 예제는 `--continue`와 `--session`으로 다시 열었을 때 단계가 살아 있는지 확인합니다. 기록이 없을 때만 플래그 값을 씁니다.

---

## `ctx` API: 실행 중인 세션 다루기 (`OMP-26`)

`pi`가 등록용이라면, 핸들러와 `execute`가 받는 `ctx`는 지금 세션을 다루는 객체입니다.

| API | 하는 일 | 자주 틀리는 점 |
|---|---|---|
| `ctx.invokeTool(params)` | 같은 이름의 내장 도구에 일을 넘깁니다 | 첫 인자는 도구 이름이 아니라 `params`. 내장 도구를 덮어쓴 도구의 `execute`에서만 있습니다 |
| `ctx.addAdditionalContext(text)` | 다음 턴에 참고 문구를 넣습니다 | 도구의 `execute`에서만 있습니다. `tool_result` 훅에서는 `additionalContext` 필드로 돌려줍니다 |
| `ctx.hideSkill(name)` / `ctx.unhideSkill(name)` | 스킬을 목록에서 감추거나 되돌립니다 | 감춰도 `skill://<이름>`으로는 읽힙니다. 접근 차단이 아닙니다 |
| `ctx.getSystemPrompt()` | 현재 시스템 프롬프트 | `string[]`이므로 검색하려면 `join`합니다 |
| `ctx.getContextUsage()` | 토큰 사용량 | 바로 값이 나옵니다 |
| `ctx.getContextBreakdown()` | 항목별 토큰 | `await`를 빠뜨리면 `{}`로 보입니다 |

### 내장 도구 덮어쓰기

이름이 `read`인 도구를 등록하면 내장 `read` 대신 불립니다. 실제 일은 `ctx.invokeTool`로 넘기고 앞뒤에 필요한 처리만 더합니다.

```typescript
async execute(_toolCallId: string, params: any, _signal: any, _onUpdate: any, ctx: any) {
  …
  const nativeResult = await ctx.invokeTool(params);
  …
  ctx.addAdditionalContext(note);
  …
  return nativeResult;
}
```

### 긴 도구 결과를 보내기 직전에 줄이기

`context` 훅은 모델에게 보낼 메시지 사본을 고쳐 `{ messages }`로 돌려줍니다. 예제는 500자가 넘는 `read` 결과를 `[CONTEXT-PRUNED tool=read origChars=… lines=… head="…"]` 한 줄로 바꿉니다.

세션 파일에는 원본이 그대로 남습니다. 토큰을 아끼면서 기록도 보존할 수 있지만, 바로 그 이유로 비밀값을 가리는 데 쓰면 안 됩니다. 비밀값은 `tool_result`에서 처리하세요.

---

## 브랜치 보호, 포맷 검사, 이벤트 버스 (`OMP-27`)

### `edit`의 대상 파일은 `path`에 없다

`write`는 `{ path, content }`를 받지만, `edit`은 `{ input: "@@:open <경로>\n@@:find\n…" }` 형식의 패치 문자열을 받습니다. 경로는 문자열 안에 있습니다.

```typescript
function extractTargetPaths(toolName: string, input: any): string[] {
  const targets: string[] = [];
  if (typeof input?.path === "string" && input.path.trim()) {
    targets.push(input.path.trim());
  }
  if (toolName === "edit" && typeof input?.input === "string") {
    for (const line of input.input.split(/\r?\n/)) {
      const match = /^@@:open\s+(.+?)\s*$/.exec(line);
      if (match && match[1]) {
        targets.push(match[1].trim());
      }
    }
  }
  return Array.from(new Set(targets));
}
```

훅이 받는 `event.input`에는 `input` 문자열만 있고 `path`가 없으므로, 경로만 보는 가드는 `edit`을 놓칩니다. 패치 하나로 여러 파일을 고칠 수도 있으니 `@@:open` 줄을 모두 모으세요.

### 보호 브랜치에서는 쓰기를 막는다

`pi.exec`로 현재 브랜치를 확인하고, `main`이나 `master`면 `write`와 `edit`을 막습니다. 보호할 브랜치 목록은 환경 변수 `OMP_PROTECTED_BRANCHES`로 바꿉니다. 이 가드도 `bash`로 파일을 고치는 길은 막지 않습니다.

### 저장 직후 문법을 검사한다

파일을 쓴 뒤 `tool_result`에서 Python은 `ast.parse`로, JSON은 `JSON.parse`로 검사하고 결과를 도구 출력 끝에 붙입니다. 통과하면 `[FORMAT-GUARD:OK]`, 실패하면 `[FORMAT-GUARD:ERROR]`와 오류 위치가 보이므로 모델이 다음 턴에 바로 고칠 수 있습니다. Python은 `-B` 옵션으로 실행해 저장소에 `__pycache__`가 남지 않게 합니다.

### `pi.events`: 확장끼리 느슨하게 연결하기

정책을 정하는 확장과 기록하는 확장을 나눕니다. 둘은 이벤트 이름만 약속합니다.

```typescript
// 01-branch-and-format.ts
pi.events.emit("guard:event", { kind: "branch_blocked", toolName: event.toolName, branch, targets });

// 02-audit-listener.ts
pi.events.on("guard:event", (payload: Record<string, unknown>) => { … });
```

기록 방식을 파일에서 사내 수집 서버로 바꿔도 가드 코드는 그대로입니다.

---

## 위험 명령 가드를 테스트 가능하게 만들기 (`OMP-28`)

정규식이 늘어나면 확장 안에서 고치기가 두려워집니다. OMP-28은 판정과 연결을 나눕니다.

```text
.omp/extensions/danger-guard/
├── index.ts      # OMP와 연결: 플래그, tool_call, 감사 로그
└── rules.mjs     # 판정만: 문자열을 받아 { blocked, ruleId, … }를 돌려줌
tests/rules.test.mjs   # rules.mjs를 직접 검사 (264건)
```

`rules.mjs`는 OMP를 모르는 순수 함수이므로 모델 없이 `node --test tests/rules.test.mjs`로 바로 검사할 수 있습니다.
규칙은 아홉 종류입니다. 루트·홈 재귀 삭제, 강제 푸시, `git reset --hard`, 내려받아 바로 셸 실행, `chmod -R 777`, `DROP TABLE` 계열, 디스크 덮어쓰기, Docker 전체 정리, 포크 폭탄과 환경 변수 유출입니다.

검사 목록에는 막아야 할 명령만큼 통과해야 할 명령도 넣습니다.

| 명령 | 판정 | 이유 |
|---|---|---|
| `echo "rm -rf /"` | 허용 | 출력할 문자열일 뿐입니다 |
| `echo "$(rm -rf /)"` | 차단 | 큰따옴표 안의 명령 치환은 실행됩니다 |
| `echo "rm -rf /" \| sh` | 차단 | 셸로 넘기면 실행됩니다 |
| `git push --force-with-lease` | 허용 | 남의 커밋을 덮어쓰지 않도록 확인하는 방식입니다 |
| `rm -rf ./dist` | 허용 | 대상이 구체적인 하위 폴더입니다 |
| `rm -rf ..`, `rm -rf /home/이름`, `rm -rf /etc/nginx` | 차단 | 상위·홈·시스템 폴더입니다 |
| `echo x & rm -rf /` | 차단 | `&` 하나도 명령을 나눕니다 |
| `git -C repo reset --hard` | 차단 | git 전역 옵션이 끼어도 같은 명령입니다 |
| `bash <(curl …)` | 차단 | 파이프가 없어도 내려받은 코드를 실행합니다 |

마지막 세 줄은 이 엔진의 첫 버전이 실제로 놓쳤던 명령입니다. 처음에는 셸 문법을 직접 해석해 오탐을 줄이려 했는데, 잘못 해석한 만큼 우회로가 생겼습니다. 지금은 순서를 바꿨습니다.

1. 기본은 원문 전체를 규칙으로 검사합니다.
2. 따옴표와 일반 글자만으로 된 단순한 명령일 때만 `echo`·`grep`의 인자를 글자로 보고 통과시킵니다.
3. 너무 길어 검사하기 어려운 명령은 막습니다.

대신 `ls # git push --force`처럼 무해한 주석이 막히기도 합니다. 가드에서는 모르는 것을 통과시키는 것보다 이쪽이 안전합니다. 새로 찾은 우회는 고치면서 테스트에도 남겨 두세요.

> **함정 — 명령 가드는 샌드박스가 아닙니다**: `X=rm; $X -rf /`처럼 변수에 나눠 담거나, `bash cleanup.sh`처럼 파일 안에 있거나, Python 코드로 지우는 경우는 이 엔진도 통과시킵니다(실험). 실수를 줄이는 장치로 쓰고, 믿을 수 없는 코드는 컨테이너나 가상 머신에서 실행하세요.

### 관찰 먼저, 차단은 나중에

```typescript
if (activeMode === "audit") {
  appendAudit({ event: "audit_hit", mode: activeMode, ruleId: verdict.ruleId, category: verdict.category, command });
  return;
}
```

1. `omp --guard-mode audit`으로 며칠 돌리며 `audit_hit` 기록을 모읍니다.
2. 정상 작업이 걸린 규칙은 고치고, 그 명령을 테스트에 추가합니다.
3. 기본값인 `enforce`로 돌아와 실제로 막습니다.

> **함정 — 규칙끼리 조언이 어긋날 수 있습니다**: `git reset --hard`를 막으면서 `git stash`를 권하기 쉽지만, `bash.gitGuard`를 켜면 메인 체크아웃에서 `git stash`도 막힙니다. 그래서 이 예제의 안내문은 "먼저 커밋해 두거나 `git reset --soft`"를 권합니다. 가드를 여러 겹 쓴다면 안내문이 권하는 명령이 다른 가드에 걸리지 않는지 확인하세요.

---

## 확장 로딩 경계 (`OMP-28` · `OMP-32`)

저장소의 `.omp/extensions/`는 열자마자 실행되는 코드입니다. 공식 문서 기준으로 OMP는 폴더별 신뢰 확인을 하지 않으므로(`ctx.isProjectTrusted()`는 항상 `true`), 남의 저장소에서는 로딩 범위를 직접 정해야 합니다.

| 실행 방법 | 프로젝트 확장 자동 로드 | 직접 지정한 확장 | 용도 |
|---|---|---|---|
| 기본 | 됨 | `-e`로 추가 | 믿을 수 있는 저장소 |
| `--no-extensions` | 안 됨 | 없음 | 문제 원인을 좁힐 때 |
| `--no-extensions -e <파일>` | 안 됨 | `-e`만 | 확장 하나만 시험할 때 |
| `--trusted-extension <절대 경로>` | 안 됨 | 적은 파일만 | CI, 외부 기여 PR 검사 |

`--trusted-extension`에 상대 경로를 주거나 `-e`와 함께 쓰면 시작하지 않고 종료 코드 2로 끝납니다. 공식 문서 기준으로 지정한 파일을 불러오지 못해도 시작을 멈춥니다. 가드가 빠진 채 조용히 실행되는 일을 막아 줍니다.

`--no-extensions`가 모든 것을 끄지는 않습니다. 스킬·규칙·MCP 서버는 각자의 플래그(`--no-skills`, `--no-rules`, `--only-mcp`)로 따로 제한합니다.

---

## 플러그인: 여러 자산을 한 폴더로 묶기 (`OMP-32`)

스킬, 규칙, 명령, 도구, MCP 서버를 함께 배포할 때 플러그인으로 묶습니다. 레지스트리에 올리기 전에 `--plugin-dir`로 로컬 폴더를 바로 시험할 수 있습니다.

```text
local-plugins/acme-kit/
├── .omp-plugin/plugin.json            # 이름·버전·설명
├── skills/release-checklist/SKILL.md
├── rules/acme-policy.md               # alwaysApply: true
├── commands/audit.md                  # /acme-kit:audit
├── tools/acme_probe.ts                # 커스텀 도구
├── .mcp.json                          # 함께 띄울 MCP 서버
└── mcp_server.py
```

| 자산 | OMP에서 보이는 이름 | 확인 |
|---|---|---|
| 스킬 | `release-checklist` | OMP-32가 직접 검증 |
| 명령 | `/acme-kit:audit` | OMP-32가 직접 검증 |
| 도구 | `acme_probe` | OMP-32가 직접 검증 |
| MCP 도구 | `mcp__acme_kit_healthmcp_health` | OMP-32가 직접 검증 |
| `agents/`, `hooks/pre`, `hooks/post` | — | 공식 문서 기준. 이 예제에는 없습니다 |

플러그인 안에서 자기 파일을 가리킬 때는 `${OMP_PLUGIN_ROOT}`를 씁니다. 설치 위치가 달라져도 경로가 맞습니다.

```json
{
  "mcpServers": {
    "healthmcp": {
      "type": "stdio",
      "command": "python3",
      "args": ["${OMP_PLUGIN_ROOT}/mcp_server.py"]
    }
  }
}
```

```bash
# 설치하지 않고 이번 실행에서만 사용
omp --plugin-dir ./local-plugins/acme-kit -p "/acme-kit:audit billing"

# 설치 상태와 문제 진단
omp plugin list --json
omp plugin doctor --json
```

`tools/`의 파일은 확장과 달리 도구 객체를 돌려주는 함수를 내보냅니다. 훅이 필요한 코드는 `tools/`에 둘 수 없으므로 확장으로 만드세요. 공식 문서 기준으로 `package.json`의 `omp.extensions`에 적은 확장은 플러그인을 설치할 때 함께 불러옵니다.

> **함정 — `--no-extensions`는 자동으로 찾은 플러그인 도구도 끕니다**: 플러그인의 스킬은 보이는데 `tools/`의 도구만 없다면 이 플래그부터 확인하세요.

### 팀에 배포하기 (공식 문서 `omp://marketplace.md` 기준)

플러그인 목록을 담은 저장소를 마켓플레이스라고 합니다. 저장소 루트의 `.omp-plugin/marketplace.json`에 목록을 적습니다. 이 파일이 없으면 Claude Code 형식인 `.claude-plugin/marketplace.json`을 읽습니다.

```bash
omp plugin marketplace add owner/repo
omp plugin install --dry-run --scope project name@marketplace
omp plugin install --scope project name@marketplace
```

`--scope project`는 이 저장소에만, 기본값인 `user`는 모든 프로젝트에 설치합니다. 외부 저장소가 필요해 예제에서는 실제 설치까지 실행하지 않았습니다.

---

## 서브에이전트 정의하기 (`OMP-06` · `OMP-30`)

서브에이전트는 별도의 컨텍스트에서 일하고 결과만 돌려주는 에이전트입니다. OMP에는 다섯 종류가 들어 있습니다: `scout`, `reviewer`, `security-reviewer`, `task`, `sonic`. 내장 정의를 꺼내 고치거나 새로 만들 수 있습니다.

```bash
omp agents unpack --project              # .omp/agents/ 에 원본을 꺼냄
omp agents unpack --dir /tmp/omp-agents --json
```

```markdown
---
name: compliance-auditor
description: 읽기 전용 컴플라이언스 감사 서브에이전트. 정책 파일만 검사하며 수정·실행 도구를 갖지 않는다.
tools:
  - read
  - grep
---
[COMPLIANCE-AUDITOR-SYS]
당신은 팀의 읽기 전용 컴플라이언스 감사 서브에이전트입니다.
파일을 수정하거나 셸 명령을 실행하지 말고, 정책 항목의 준수 여부와 근거 파일·줄 번호만 간결하게 보고하세요.
```

`description`은 부모가 누구에게 맡길지 고르는 근거이고, 본문은 서브에이전트의 시스템 프롬프트가 됩니다. 이름이 같으면 프로젝트, 사용자, 내장 순으로 앞선 정의를 씁니다(공식 문서 기준).

| 프런트매터 | 뜻 | 생략하면 |
|---|---|---|
| `tools` | 쓸 수 있는 내장 도구 | 기본 도구 전체 |
| `mcp` | 볼 수 있는 MCP 서버 | 부모가 보는 서버 전부 |
| `skills` | 볼 수 있는 스킬 | 부모의 스킬 전부 |
| `model` | 모델 또는 `@역할` | 부모와 설정을 따름 |

> **함정 — `tools`만으로는 읽기 전용이 아닙니다**: 공식 문서 기준으로 `tools`는 내장 도구에만 적용되고 MCP·확장 도구는 그대로 남습니다. 쓰기 가능한 MCP 서버가 있는 프로젝트라면 `mcp: none`이나 허용할 서버 이름을 함께 적으세요.

---

## 병렬 위임: `task` 배치 (`OMP-30`)

부모가 `task`를 한 번 부르면 `tasks`의 항목마다 서브에이전트가 하나씩 뜹니다.

```json
{
  "context": "# Goal\nRun parallel read-only code scout and compliance audit on sample_app/.",
  "tasks": [
    {
      "name": "ScoutService",
      "agent": "scout",
      "task": "# Target\nRead sample_app/service.py and summarize exported functions.",
      "solutionSpace": "read-only inspection of sample_app/service.py"
    },
    {
      "name": "AuditPolicy",
      "agent": "compliance-auditor",
      "task": "# Target\nRead sample_app/policy.yml and verify encryption & secret policy.",
      "solutionSpace": "read-only compliance audit of sample_app/policy.yml"
    }
  ],
  "wake": "all"
}
```

| 필드 | 필수 | 설명 |
|---|---|---|
| `context` | 예 | 모든 서브에이전트가 공유하는 배경 |
| `tasks[].task` | 예 | 혼자 읽고 일할 수 있는 지시. 부모의 대화는 보이지 않습니다 |
| `tasks[].solutionSpace` | 예 | 답이 정해진 일인지, 열어 두고 찾을 일인지 |
| `tasks[].agent` | 아니요 | 항목마다 지정합니다. 최상위에 쓰면 거부됩니다(공식 문서 기준) |
| `wake` | 아니요 | `each`는 끝나는 대로, `all`은 모두 끝난 뒤 한 번에 알립니다 |

호출은 바로 작업 ID를 돌려주고, 결과는 나중에 자동으로 도착합니다. `-p` 실행도 `async.printWake`(기본 `true`) 덕분에 결과가 올 때까지 끝나지 않습니다. 긴 결과의 전문은 `agent://ScoutService`, 과정은 `history://ScoutService`로 읽습니다(공식 문서 기준).

```yaml
task:
  disabledAgents:
    - sonic
  maxConcurrency: 4
  agentModelOverrides:
    scout: fake/fast-scout
    compliance-auditor: fake/audit-model
```

탐색은 빠른 모델에, 판단은 강한 모델에 맡기는 식으로 나눕니다. 예제는 두 서브에이전트가 각각 지정한 모델로 요청을 보내고, 받는 도구 목록도 서로 다른지 확인합니다. `maxConcurrency`의 기본값은 32이므로, 요금이나 호출 한도가 걱정되면 낮추세요.

나누기 좋은 일은 서로 기다리지 않는 조사와 검토입니다. 같은 파일을 여럿이 고치면 충돌하므로, 그럴 때는 다음 절의 격리를 함께 씁니다.

---

## 워크트리와 `bash.gitGuard`로 격리하기 (`OMP-31`)

워크트리는 한 저장소의 파일을 다른 폴더에 따로 펼쳐 놓는 Git 기능입니다. 에이전트마다 하나씩 주면 서로의 수정이 섞이지 않습니다.

```bash
omp worktree add -b feat/wt-demo ~/.omp/wt/feat-demo -C .
omp worktree add --detach ~/.omp/wt/review HEAD -C .
omp worktree list --json
omp worktree clear --dry-run --json      # 지울 것을 미리 보기
```

`clear`는 살아 있는 워크트리를 남깁니다. `--all`을 붙이면 그것까지 지우므로 `--dry-run`으로 먼저 확인하세요.

### `gitGuard`는 장소에 따라 다르게 동작한다

`bash.gitGuard: true`는 작업을 날릴 수 있는 Git 명령을 다룹니다. 기본값은 꺼짐입니다.

| 명령 | 메인 체크아웃 | 연결된 워크트리 |
|---|---|---|
| `git reset --hard` | 막음. 변경 내용 보존 | 실행. 직전 상태를 `refs/omp/discarded`에 저장 |
| `git stash` | 막음 | 실행 |
| `git status --short` | 실행 | 실행 |

메인 체크아웃은 사람과 다른 세션이 함께 쓰는 곳이라 막고, 전용 워크트리에서는 자유를 주되 되돌릴 길을 남깁니다. 버린 변경은 `git stash apply --index <sha>`로 되살립니다.

### 서브에이전트마다 격리하기

```yaml
bash:
  gitGuard: true
task:
  isolation:
    enabled: true
    merge: patch
    apply: true
worktree:
  onExit: keep
  clone: true
```

`task.isolation.enabled`를 켜면 `task` 항목에 `isolated: true`를 쓸 수 있습니다. 표시한 서브에이전트만 별도 작업 공간에서 일하고, 성공하면 변경이 패치로 부모에 합쳐집니다. 합치기 전에 직접 보고 싶다면 `apply: false`로 두세요. 예제는 이 설정이 읽히는 것까지 확인하며, 격리된 `task`를 실제로 실행하지는 않습니다. 실행 방식은 공식 문서(`omp://tools/task.md`) 기준입니다.

> **함정 — 워크트리에 `.env`도 따라갑니다**: 설정 설명에 따르면 `worktree.clone`(기본 `true`)은 `node_modules`처럼 Git이 무시하는 파일까지 복제합니다. `.env`나 서명 키도 포함됩니다. 믿기 어려운 코드를 돌릴 워크트리라면 끄세요.

> **함정 — `worktree.base`는 상대 경로를 무시합니다**: 절대 경로나 `~/`로 시작하는 경로만 받습니다. CI에서는 환경 변수 `OMP_WORKTREE_DIR`이 가장 우선합니다.

---

## 직접 해 보기

```bash
# 1. 가드 규칙만 빠르게 검사
cd examples/omp/28-extension-danger-rules-and-testing
node --test tests/rules.test.mjs

# 2. 로컬 플러그인이 등록한 자산 확인
cd ../32-plugin-dir-and-marketplace-layout && python3 check.py

# 3. 병렬 서브에이전트가 받는 모델과 도구 확인
cd ../30-subagents-task-parallel-and-custom && python3 check.py
```

1. OMP-08의 가드가 `bash`의 `cat .env`도 막도록 고쳐 보세요.
2. `rules.mjs`에 `kubectl delete namespace` 규칙을 더하고, 막을 명령과 통과할 명령을 테스트에 하나씩 추가하세요.
3. `compliance-auditor`에 `glob`을 허용하고 `check.py`의 어느 항목이 달라지는지 보세요.

---

## 다음 단계

- [5장: 보안과 문제 해결](05-security-and-troubleshooting.md) — 승인 모드와 인터셉터, 비밀값 관리, 헤드리스 출력과 RPC, 방식별 비교, CI 파이프라인
- [3장: 스킬과 MCP](03-skills-and-mcp.md) — 플러그인에 넣을 스킬과 MCP 서버를 만드는 법
