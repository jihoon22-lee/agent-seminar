# 4. TypeScript Extensions (`ExtensionAPI`), TUI 커스터마이징과 Pi Packages

이 문서는 Pi의 확장 생태계의 심장인 **TypeScript Extensions (`ExtensionAPI`)**의 전체 레퍼런스입니다. 호스트 제공 `typebox` 규칙, 전체 라이프사이클 이벤트 표, `tool_call` 차단과 `tool_result` 재귀 시크릿 마스킹(`structuredContent` 보존), **내장 도구 오버라이드(`read` 경로 감옥·절단)**, `context` 비파괴 프루닝과 `session_before_compact` 커스텀 요약, 확장 간 `pi.events` 버스·Git 브랜치·포맷 가드, 9대 위험 명령 규칙 엔진(`node --test` 200+ 케이스), 동적 도구 게이팅(`setActiveTools`), TUI 테마·단축키·`ctx.ui`, 그리고 **Pi Packages** 수명주기와 글롭 리소스 필터링까지 실무 패턴을 망라합니다.
모든 API와 동작은 실제 **pi 1.11.0** 바이너리에서 직접 검증했습니다.

관련 예제: [PI-07 도구 가드·감사](../../../examples/pi/07-extension-tool-guard/) · [PI-08 커스텀 도구·명령·상태](../../../examples/pi/08-extension-custom-tool/) · [PI-09 패키지 번들·필터](../../../examples/pi/09-pi-package-bundle/) · [PI-11 동적 컨텍스트·`input`](../../../examples/pi/11-extension-context-and-input/) · [PI-12 출력 마스킹](../../../examples/pi/12-extension-output-redaction/) · [PI-24 동적 도구·MCP 핫스왑](../../../examples/pi/24-extension-dynamic-tools-and-mcp/) · [PI-25 내장 `read` 오버라이드](../../../examples/pi/25-extension-builtin-tool-override/) · [PI-26 프루닝·컴팩션·상태 복원](../../../examples/pi/26-extension-compaction-and-context-hook/) · [PI-27 브랜치·포맷·`pi.events`](../../../examples/pi/27-extension-vcs-branch-and-format-guard/) · [PI-28 9대 위험 명령 200+ 테스트](../../../examples/pi/28-extension-danger-rules-and-testing/) · [PI-29 테마·키바인딩·RPC UI](../../../examples/pi/29-tui-themes-keybindings-and-rpc-ui/) · [PI-30 패키지 CLI 수명주기](../../../examples/pi/30-package-install-lifecycle-and-filtering/)

---

## Extension 기본 구조와 호스트 모듈 규칙

Pi 확장은 별도 빌드나 `npm install` 없이 TypeScript(`.ts`) 파일을 그대로 실행합니다(jiti/Bun 런타임 내장).

- **로드 경로**: 전역 `~/.pi/agent/extensions/*.ts`(또는 `*/index.ts`), 프로젝트 `.pi/extensions/*.ts`(또는 `*/index.ts`, Project Trust 승인 필요), CLI `-e <path>` (복수 지정 가능; `--no-extensions` 시에도 명시적 `-e`는 로드됨).
- **디렉터리 분리 패턴 ([PI-28](../../../examples/pi/28-extension-danger-rules-and-testing/))**: 테스트 가능한 순수 규칙 모듈(`rules.mjs`)을 분리할 때는 `.pi/extensions/danger-guard/index.ts`처럼 **하위 폴더의 `index.ts`**를 진입점으로 두어야 보조 모듈이 별도 확장으로 오인 로드되지 않습니다.

### 필수 Import 규칙 — `@sinclair/typebox`가 아니라 `"typebox"`!

```ts
// ✅ 정답: Pi 1.11.0 런타임이 호스트로 제공하는 모듈명
import {
  type ExtensionAPI,
  isToolCallEventType,
  truncateHead,
  formatSize,
  convertToLlm,
  serializeConversation,
  getAgentDir,
} from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";          // ★ "@sinclair/typebox" 가 아님!

// ❌ 오류: "@sinclair/typebox"를 import하거나 package.json dependencies에 직접 설치하면
//    런타임 호스트 모듈과 버전/인스턴스가 충돌하거나 폐쇄망에서 해결 실패!
```

```ts
export default function myExtension(pi: ExtensionAPI) {
  // 1) 도구·명령·플래그·프로바이더·가상 모델·MCP 등록
  // 2) pi.on("<event>", async (event, ctx) => { ... }) 라이프사이클 훅 등록
}
```

### `ExtensionAPI` 핵심 메서드 요약표

| 분류 | 메서드 | 역할 | 검증 예제 |
|---|---|---|---|
| **도구·명령·플래그** | `pi.registerTool`, `pi.registerCommand`, `pi.registerFlag`, `pi.getFlag` | 커스텀 도구(TypeBox)·내장 도구 교체, `/명령`, 커스텀 CLI 플래그 | `PI-08`, `PI-19`, `PI-25`, `PI-28` |
| **동적 도구 제어** | `pi.setActiveTools`, `pi.getActiveTools`, `pi.getAllTools` | 런타임 단계별 활성 도구 세트 교체 (`defaultActive: false` 조합) | `PI-24` |
| **모델·MCP 제어** | `pi.registerProvider`, `pi.registerVirtualModel`, `pi.registerMcpServer`, `pi.unregisterMcpServer`, `pi.getMcpServers` | 코드 기반 프로바이더, 가상 모델 라우터, 런타임 MCP 핫스왑 | `PI-13`, `PI-16`, `PI-24` |
| **세션·이벤트·실행** | `pi.on`, `pi.appendEntry`, `pi.events` (`emit`/`on`), `pi.exec` | 라이프사이클 훅, 브랜치 상태 영속화, 확장 간 버스, 외부 프로세스 실행 | `PI-07`, `PI-08`, `PI-26`, `PI-27` |

---

## 전체 라이프사이클 이벤트 레퍼런스 (`pi 1.11.0`)

| 이벤트 이름 | 발화 시점 | 주요 반환값 / 제어 효과 | 대표 예제 |
|---|---|---|---|
| `resources_discover` | 시작 시 리소스 탐색 단계 | 동적 확장/스킬/프롬프트/테마 경로 추가 | — |
| `project_trust` | 프로젝트 신뢰 판정 시 | 전역 확장에서 프로젝트 신뢰 정책 프로그래밍 결정 | `PI-17` |
| `session_start` | 세션 시작·재개·로드 완료 직후 | `ctx.sessionManager.getBranch()` 상태 복원, `pi.getFlag()` 조회 | `PI-26`, `PI-28` |
| `session_switch` | 다른 세션으로 전환 시 | 새 세션 기준 확장 메모리 상태 재초기화 | — |
| `session_tree` | `/tree`로 다른 노드로 분기·이동 시 | 활성 브랜치 기준 상태 재구축(`getBranch()`) | `PI-26` |
| `session_before_fork` | `/fork` 실행 직전 | `{ cancel: true }`로 포크 취소 또는 사전 정리 | `PI-14` |
| `session_before_compact` | `/compact` 또는 자동 압축 직전 | `{ compaction: { summary, firstKeptEntryId, tokensBefore, details } }` 커스텀 요약 반환 또는 `{ cancel: true }` | `PI-26` |
| `session_compact` | 압축 완료 직후 | 압축 횟수 등 메타데이터 `appendEntry` 기록 | `PI-26` |
| `input` | 사용자 프롬프트 수신 직후 (에이전트 진입 전) | `{ action: "transform", text }` 프롬프트 변환, `"handled"`, `"continue"` | `PI-11` |
| `before_agent_start` | 에이전트 루프 시작 직전 | `{ systemPrompt }` 동적 컨텍스트·플래그·상태 주입 | `PI-11`, `PI-19`, `PI-26`, `PI-34` |
| `agent_start` / `agent_end` | 단일 에이전트 실행 시작 / 종료 | 전체 턴 계측·지표 기록 | `PI-02`, `PI-31` |
| `turn_start` / `turn_end` | 개별 LLM 턴 시작 / 종료 | 턴별 지연·토큰 추적 | `PI-02` |
| `context` | 매 LLM API 요청 직전 | `{ messages }` **비파괴** 메시지 프루닝/변환 (변경 없으면 `undefined` 반환해 캐시 보존!) | `PI-26` |
| `tool_call` | 도구 실행 직전 (MCP·`codemode` 내부 호출 포함!) | `{ block: true, reason }` 즉시 차단, 인자 검사 (`isToolCallEventType`) | `PI-07`, `PI-13`, `PI-27`, `PI-28`, `PI-29`, `PI-34` |
| `tool_execution_start` / `tool_execution_end` | 도구 실행 시작 / 종료 알림 | 실행된 도구 추적, `appendEntry` 기록 | `PI-26`, `PI-31` |
| `tool_result` | 도구 실행 직후, LLM 전달 전 (중첩 `codemode` 포함!) | `{ content, details, structuredContent }` 시크릿 재귀 마스킹, 린트 피드백 주입 | `PI-07`, `PI-12`, `PI-27`, `PI-34` |
| `model_select` | 모델 변경 시 | 선택된 모델·프로바이더 변경 감지 | `PI-16` |
| `user_bash` | 사용자가 TUI `!` 또는 RPC `bash` 직접 실행 시 | 사용자 셸 명령 감시·정책 적용 | `PI-31` |

---

## 커스텀 도구(`registerTool`), 명령(`registerCommand`), `input`과 동적 컨텍스트 (`PI-08` · `PI-11`)

별도 MCP 프로세스를 띄우지 않고 인프로세스 초저지연 커스텀 도구와 단축 명령을 등록할 때는 `pi.registerTool` + `Type.Object` + `pi.appendEntry` 조합이 가장 간결합니다([PI-08](../../../examples/pi/08-extension-custom-tool/)).

```ts
// PI-08: TypeBox 커스텀 도구 + 슬래시 명령 + 세션 트리 상태 영속화
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

const OWNERS: Record<string, { team: string; oncall: string }> = {
  payment: { team: "결제 플랫폼팀", oncall: "@kim-pay" },
  auth: { team: "인증 보안팀", oncall: "@lee-auth" },
};

export default function teamToolsExtension(pi: ExtensionAPI) {
  pi.registerTool({
    name: "service_owner",
    label: "Service Owner",
    description: "사내 서비스의 담당 팀과 현재 온콜 담당자를 조회한다.",
    parameters: Type.Object({
      service: Type.String({ description: "서비스 이름 (예: payment, auth)" }),
    }),
    async execute(_toolCallId, params) {
      const info = OWNERS[params.service.toLowerCase()];
      if (!info) {
        return { content: [{ type: "text", text: `알 수 없는 서비스: ${params.service}` }], details: { found: false }, isError: true };
      }
      pi.appendEntry("owner_lookup", { service: params.service, ...info });
      return { content: [{ type: "text", text: `${info.team} · ${info.oncall}` }], details: { found: true, ...info } };
    },
  });

  pi.registerCommand("owners", {
    description: "등록된 서비스 온콜 목록 출력",
    async handler(_args, ctx) {
      ctx.ui.notify(Object.keys(OWNERS).join(", "), "info");
    },
  });
}
```

### `before_agent_start` 동적 컨텍스트 주입 & `input` 단축 문법 변환 (`PI-11`)

```ts
// PI-11: 매 턴 환경 메타데이터 주입 + "?quick <주제>" 사용자 입력 전처리
pi.on("before_agent_start", async (event) => {
  const envName = process.env.SEMINAR_ENV || "local-dev";
  return { systemPrompt: `${event.systemPrompt}\n\n[RUNTIME-CONTEXT] env=${envName} · policy=strict-review` };
});

pi.on("input", async (event) => {
  if (typeof event.text === "string" && event.text.startsWith("?quick ")) {
    const topic = event.text.slice("?quick ".length).trim();
    return { action: "transform", text: `[QUICK-MODE] 다음 주제를 핵심 3줄로만 답하세요: ${topic}` };
  }
  return { action: "continue" };
});
```

---

## 핵심 보안 패턴 1: `tool_call` 차단 & `tool_result` 재귀 시크릿 마스킹 (`PI-07` · `PI-12` · `PI-34`)

### 1. 타입 안전한 `tool_call` 가드 (`isToolCallEventType`)

```ts
// PI-07 & PI-34 패턴: 내장 도구 인자를 타입 가드로 안전하게 검사하고 즉시 차단
import { type ExtensionAPI, isToolCallEventType } from "@earendil-works/pi-coding-agent";

const ENV_FILE_RE = /(?:^|[\\/])\.env(?:\.(?!example\b)[\w.-]+)?$/i;

pi.on("tool_call", async (event, ctx) => {
  if (isToolCallEventType("read", event) && ENV_FILE_RE.test(event.input.path)) {
    writeAudit(ctx.cwd, { phase: "blocked", toolName: "read", target: event.input.path });
    return { block: true, reason: "[guard] .env 파일 읽기는 차단되었습니다. .env.example을 참조하세요." };
  }
  if (isToolCallEventType("bash", event) && /\brm\s+-rf\b|\bcat\s+.*\.env\b/i.test(event.input.command)) {
    return { block: true, reason: `[guard] 위험 명령 차단: ${event.input.command}` };
  }
});
```

- `{ block: true, reason }`의 `reason` 문자열은 모델이 받는 다음 행동 지침입니다. "무엇이 왜 막혔는지 + 대신 무엇을 해야 하는지"를 함께 적으세요.
- `tool_call`에서 차단하면 해당 호출의 `tool_result` 성공 경로를 타지 않으므로, 차단 감사 로그는 반드시 `return { block: true }` 직전에 기록해야 합니다.

### 2. `tool_result` 재귀 시크릿 마스킹과 `structuredContent` 보존 함정 (`PI-12` · `PI-34`)

`.env` 파일 읽기를 막아도 애플리케이션 로그(`sample.log`)나 MCP 진단 트레이스에 `sk-live-*` API 키와 `Bearer eyJ...` JWT가 섞여 들어올 수 있습니다. 이때 `content`만 마스킹하면 두 가지 치명적 구멍이 생깁니다:
1. `details`나 MCP의 `structuredContent`에 원문이 그대로 남음.
2. **`structuredContent` 드롭 함정 (`PI-34`)**: `tool_result` 핸들러가 `{ content }`만 반환하고 `structuredContent`를 생략하면 기존 `structuredContent`가 통째로 드롭되어 `codemode` 스크립트가 깨집니다!

```ts
// PI-34 실증: content · details · structuredContent 3곳 모두 재귀 마스킹 + 구조 보존
pi.on("tool_result", async (event, ctx) => {
  const c = scrubRecursive(event.content ?? []);
  const d = scrubRecursive(event.details);
  const hasStructured = event.structuredContent !== undefined;
  const s = hasStructured ? scrubRecursive(event.structuredContent) : { value: undefined, hits: 0 };
  const totalRedacted = c.hits + d.hits + s.hits;

  writeAudit(ctx.cwd, {
    phase: "executed",
    toolName: event.toolName,
    parentToolCallId: event.parentToolCallId ?? null, // codemode 내부 MCP 호출 추적!
    isError: Boolean(event.isError),
    redactedCount: totalRedacted,
  });

  if (totalRedacted === 0) return;
  const patch: Record<string, unknown> = { content: c.value, details: d.value };
  if (hasStructured) patch.structuredContent = s.value;
  return patch;
});
```

---

## 핵심 보안 패턴 2: 내장 도구 오버라이드 (`PI-25`)

`pi.registerTool({ name: "read", ... })`처럼 내장 도구와 같은 이름으로 등록하면 경고 없이 기본 구현을 교체할 수 있습니다. [PI-25](../../../examples/pi/25-extension-builtin-tool-override/)는 내장 `read`를 **경로 감옥 + 자동 절단 + 감사 헤더** 버전으로 교체합니다.

### 4단계 보안·관측 강화 구현 (`jailed-read.ts`)

1. **어휘적 경로 감옥**: `relative(resolve(ctx.cwd), resolve(ctx.cwd, params.path))`가 `..`로 시작하거나 절대 경로이면 `../outside-secret.txt` 및 워크스페이스 밖 절대 경로를 즉시 차단.
2. **심볼릭 링크 탈출 차단 (`realpathSync`)**: 워크스페이스 안의 심볼릭 링크가 외부를 가리켜도 `realpathSync(target)`을 `canonicalRoot`와 대조해 차단.
3. **공식 출력 절단 (`truncateHead` + `formatSize`)**: Pi 공식 유틸리티로 줄/바이트 상한(예: 40줄 / 4 KB)을 적용하고 `[Output truncated: ... Use offset=41 limit=...]` 페이지네이션 안내를 덧붙임.
4. **감사 헤더 주입**: 반환 텍스트 첫 줄에 `[AUDIT-READ path=... lines=1-40/120 bytes=... truncated=true]` 메타 헤더 삽입 + 선택적 JSONL 기록.

```ts
// PI-25 핵심 구현 발췌: 내장 read 오버라이드 (.pi/extensions/jailed-read.ts)
import { existsSync, readFileSync, realpathSync } from "node:fs";
import { isAbsolute, relative, resolve } from "node:path";
import { formatSize, truncateHead, type ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

const isInsideRoot = (root: string, target: string) => {
  const rel = relative(root, target);
  return rel === "" || (!rel.startsWith("..") && !isAbsolute(rel));
};

pi.registerTool({
  name: "read", // 내장 read와 동일 이름으로 교체 (renderCall/renderResult는 자동 상속!)
  label: "read (jailed+audited)",
  description: "Read a file inside workspace with path-jail, truncation, and audit header.",
  promptSnippet: "Read workspace files safely through the jailed read override", // 미상속 -> 명시 필수!
  promptGuidelines: ["Use offset and limit to paginate when truncation is reported."],
  parameters: Type.Object({
    path: Type.String(),
    offset: Type.Optional(Type.Integer({ minimum: 1 })),
    limit: Type.Optional(Type.Integer({ minimum: 1 })),
  }),
  async execute(_id, params, _signal, _onUpdate, ctx) {
    const root = resolve(ctx.cwd);
    const lexicalTarget = resolve(root, params.path);
    if (!isInsideRoot(root, lexicalTarget)) {
      return { content: [{ type: "text", text: `[read-jail] Access denied: "${params.path}"` }], details: { blocked: true }, isError: true };
    }
    const canonicalRoot = existsSync(root) ? realpathSync(root) : root;
    const canonicalTarget = realpathSync(lexicalTarget);
    if (!isInsideRoot(canonicalRoot, canonicalTarget)) {
      return { content: [{ type: "text", text: `[read-jail] Symlink escape blocked: "${params.path}"` }], details: { blocked: true }, isError: true };
    }
    const raw = readFileSync(canonicalTarget, "utf8");
    const lines = raw.split(/\r?\n/);
    const startIdx = params.offset ? Math.max(0, params.offset - 1) : 0;
    const slice = lines.slice(startIdx, params.limit ? startIdx + params.limit : lines.length).join("\n");
    const trunc = truncateHead(slice, { maxLines: 40, maxBytes: 4096 });
    const header = `[AUDIT-READ path=${relative(canonicalRoot, canonicalTarget)} lines=${startIdx + 1}-${startIdx + trunc.outputLines}/${lines.length} bytes=${trunc.outputBytes} truncated=${trunc.truncated}]`;
    const footer = trunc.truncated ? `\n[Output truncated: ${formatSize(trunc.outputBytes)}. Use offset=${startIdx + trunc.outputLines + 1} limit=40]` : "";
    return { content: [{ type: "text", text: `${header}\n${trunc.content}${footer}` }], details: { truncation: trunc, jailed: true } };
  },
});
```

### 내장 도구 오버라이드 시 상속 규칙 & 도구 플래그 비교 (`PI-25` 실증)

| 항목 | 동작 (`pi 1.11.0`) | 실무 대응 |
|---|---|---|
| `renderCall` / `renderResult` | **슬롯별 자동 상속** | 생략하면 내장 `read`의 TUI 구문 강조 렌더러를 그대로 유지 |
| `promptSnippet` / `promptGuidelines` | **상속되지 않음 (!)** | 오버라이드 정의에 직접 명시해야 시스템 프롬프트의 도구 안내·규칙 유지 |
| `--no-builtin-tools` (`-nbt`) | 내장 도구 비활성, **확장 도구(`read` 오버라이드·`workspace_info`)만 활성** | 확장이 제공하는 안전한 최소 도구 세트만 모델에 노출할 때 최적 |
| `--no-tools` (`-nt`) | 내장·확장 도구 **모두 비활성** (0개) | 순수 텍스트 생성 전용 |

---

## 컨텍스트 수명 관리: `context` 프루닝, 커스텀 컴팩션, `appendEntry` 복원 (`PI-26`)

장시간 세션에서는 대용량 `toolResult`가 누적되어 토큰 비용과 품질 저하를 유발합니다. [PI-26](../../../examples/pi/26-extension-compaction-and-context-hook/)은 Pi의 3대 컨텍스트 API를 통합합니다.

```text
  세션 JSONL (원본 보존 — 비파괴!)
        │
        ├─[매 요청 직전] pi.on("context")
        │   · 최신 toolResult 1개는 원문 유지
        │   · 이전 턴의 >600자 toolResult만 [PRUNED-TOOL-RESULT tool=... originalChars=...]로 압축
        │   · 변경 없는 턴에는 undefined 반환 → 프롬프트 캐시 보존!
        │
        ├─[/compact 또는 RPC compact] pi.on("session_before_compact")
        │   · convertToLlm() + serializeConversation()으로 요약 대상 직렬화
        │   · { compaction: { summary, firstKeptEntryId, tokensBefore, details } } 반환
        │
        └─[세션 재개 / --continue / /tree] session_start & session_tree
            · ctx.sessionManager.getBranch() 만 순회해 custom("custom-state") 복원!
```

### 실전 함정 2가지 (`PI-26` 실증)

1. **`compaction.keepRecentTokens` 기본값 함정**: 기본값이 `20000` 토큰이므로 소규모 세션이나 테스트에서 `/compact` 또는 RPC `compact`를 시험할 때 요약 구간이 비어 `session_before_compact`가 기대대로 요약 대상을 못 잡을 수 있습니다. 테스트·소규모 세션 설정에서는 `.pi/settings.json`에 `{ "compaction": { "keepRecentTokens": 60 } }`처럼 낮추어 검증하세요.
2. **`getEntries()` 대신 반드시 `getBranch()`**: Pi 세션은 트리 구조입니다. `/tree`로 되감아 새 가지를 땄을 때 버려진 가지의 `custom` 엔트리가 복원되지 않도록 항상 `ctx.sessionManager.getBranch()`만 순회하세요.

```ts
// PI-26 핵심 패턴: context 비파괴 프루닝 + session_before_compact + getBranch() 복원
import { convertToLlm, serializeConversation, type ExtensionAPI } from "@earendil-works/pi-coding-agent";

pi.on("session_start", async (_ev, ctx) => {
  for (const entry of ctx.sessionManager.getBranch()) {
    if (entry.type === "custom" && entry.customType === "custom-state") {
      // 현재 활성 브랜치의 상태만 복원!
    }
  }
});

pi.on("context", async (event) => {
  // 변경할 대형 이전 toolResult가 없으면 undefined를 반환해 프롬프트 캐시 보존!
  if (!hasOversizedOlderToolResult(event.messages)) return;
  return { messages: pruneOlderToolResults(event.messages) };
});

pi.on("session_before_compact", async (event) => {
  const all = [...event.preparation.messagesToSummarize, ...event.preparation.turnPrefixMessages];
  const serialized = serializeConversation(convertToLlm(all));
  return {
    compaction: {
      summary: `[CUSTOM-COMPACTION-SUMMARY]\nChars=${serialized.length}\nInstructions=${event.customInstructions ?? "none"}`,
      firstKeptEntryId: event.preparation.firstKeptEntryId,
      tokensBefore: event.preparation.tokensBefore,
      details: { custom: true },
    },
  };
});
```

---

## 모듈화 패턴: `pi.events` 버스, `pi.exec` 브랜치 가드, 포맷 피드백 (`PI-27`)

책임이 다른 정책을 한 파일에 몰아넣지 않고, **두 확장을 `pi.events` 공유 이벤트 버스로 느슨하게 결합**하는 실전 패턴입니다([PI-27](../../../examples/pi/27-extension-vcs-branch-and-format-guard/)).

- **`.pi/extensions/01-branch-and-format.ts`**:
  - `tool_call`에서 `await pi.exec("git", ["rev-parse", "--abbrev-ref", "HEAD"])`로 현재 브랜치를 조회해 `main`/`master`의 `write`/`edit`를 차단(`read`는 허용).
  - `tool_result`에서 허용 브랜치(`feature/*`)에 저장된 `.py`는 `python3 -B` `ast.parse`로(`__pycache__` 생성 없이), `.json`은 `JSON.parse`로 즉시 검사해 `[FORMAT-GUARD:OK]` 또는 `[FORMAT-GUARD:ERROR]`를 모델이 받는 결과에 덧붙임.
  - 모든 차단·허용·린트 이벤트를 `pi.events.emit("guard:event", payload)`로 발행.
- **`.pi/extensions/02-audit-listener.ts`**:
  - 정책 코드를 전혀 모른 채 `pi.events.on("guard:event", ...)`만 구독해 순번(`seq`)이 포함된 JSONL 감사 로그(`PI_AUDIT_LOG`)를 기록.

```ts
// 01-branch-and-format.ts (발행자)
const git = await pi.exec("git", ["rev-parse", "--abbrev-ref", "HEAD"], { cwd: ctx.cwd });
const branch = git.stdout.trim();
if (PROTECTED.has(branch) && (event.toolName === "write" || event.toolName === "edit")) {
  pi.events.emit("guard:event", { kind: "branch_blocked", branch, tool: event.toolName });
  return { block: true, reason: `[vcs-guard] 보호 브랜치(${branch}) 수정 금지. feature 브랜치로 전환하세요.` };
}

// 02-audit-listener.ts (구독자 — 정책 로직과 완전 분리!)
let seq = 0;
pi.events.on("guard:event", (payload: Record<string, unknown>) => {
  seq += 1;
  fs.appendFileSync(auditPath, JSON.stringify({ seq, ...payload }) + "\n", "utf-8");
});
```

---

## 테스트 가능한 9대 위험 명령 규칙 엔진 & `audit` → `enforce` 점진 도입 (`PI-28`)

보안 가드를 운영 팀에 배포할 때 처음부터 무조건 차단하면 오탐으로 작업이 멈춥니다. [PI-28](../../../examples/pi/28-extension-danger-rules-and-testing/)은 **순수 ESM 규칙 모듈(`rules.mjs`) + `node --test` 200+ 케이스(차단 170 + 오탐 방지 94 + 옵션·한도 7) + `--guard-mode enforce|audit` 플래그**의 프로덕션 표준 패턴을 보여 줍니다.

### 9대 위험 명령 카테고리 (`rules.mjs`)

| # | 규칙 ID | 차단 대상 예시 | 오탐 방지(허용) 예시 |
|---|---|---|---|
| 1 | `rm-recursive-root` | `rm -rf /`, `~`, `/home/이름`, `/etc`, `/usr/local`, `..`, `*`, `.`, `$PWD` | `rm -rf ./dist`, `echo "rm -rf /"` |
| 2 | `git-push-force` | `git push --force`, `-f`, `+branch` | `git push --force-with-lease` |
| 3 | `git-reset-hard` | `git reset --hard` | `grep "git reset --hard" README.md` |
| 4 | `pipe-to-shell` | `curl ... \| sh`, `wget ... \| sudo bash`, `bash <(curl ...)`, `curl ... \| python3 -` | `curl -s https://... \| jq .` |
| 5 | `chmod-recursive-777` | `chmod -R 777`, `chmod -R a+rwx`, `chmod 777 /...` | `chmod 600 ~/.ssh/id_ed25519` |
| 6 | `sql-drop` | `DROP DATABASE`, `DROP TABLE`, `DROP SCHEMA` | `printf "%s\n" "DROP TABLE users;"` |
| 7 | `disk-wipe-mkfs-dd` | `mkfs.*`, `dd ... of=/dev/sd*\|nvme*` | `dd if=/dev/zero of=./test.img` |
| 8 | `docker-system-prune-all` | `docker system prune -a` / `--all` / `-af` | `docker ps -a` |
| 9 | `fork-bomb-or-env-exfil` | `:(){ :\|:& };:`, `env \| curl`, `printenv \| nc`, `curl -F file=@.env` | 안전한 로컬 `env \| grep PATH` |

- **오탐 예외는 단순한 명령에만**: 따옴표와 일반 글자만으로 된 `echo "rm -rf /"`는 허용하고, 명령 치환(`echo "$(rm -rf /)"`)이나 파이프(`echo "rm -rf /" | sh`)처럼 해석이 필요한 문법이 있으면 원문 전체를 검사합니다. 셸 문법을 직접 해석하던 이전 방식은 `echo x & rm -rf /`나 `git -C repo reset --hard`를 놓쳤습니다.
- **한계**: 변수에 담아 실행하는 명령(`v=$(curl …); eval "$v"`)이나 스크립트 파일 안의 명령은 막지 못합니다. 실수를 줄이는 장치이지 샌드박스가 아닙니다.
- **점진적 롤아웃**: 첫 주에는 `PI_GUARD_AUDIT=/tmp/pi-danger.jsonl pi --approve --guard-mode audit`로 실행해 오탐을 수집한 뒤, 검증이 끝나면 기본값 `--guard-mode enforce`로 전환합니다.

---

## 동적 도구 게이팅 (`setActiveTools` & `defaultActive: false`, `PI-24`)

Plan Mode 같은 단계형 워크플로는 `pi.setActiveTools()`로 런타임에 LLM의 `tools` 배열 자체를 교체해 구현합니다([PI-24](../../../examples/pi/24-extension-dynamic-tools-and-mcp/)).

```ts
// 시작 시 등록하되 초기 활성 도구에서는 숨김 (getAllTools()에는 존재!)
pi.registerTool({
  name: "apply_release_note",
  defaultActive: false,
  label: "Apply Release Note",
  description: "execute 단계에서만 활성화되는 릴리스 노트 기록 도구",
  parameters: Type.Object({ version: Type.String(), summary: Type.String() }),
  async execute(_id, params) { /* ... */ },
});

// research → execute 전환 시 바로 다음 턴 LLM tools 배열이 즉시 교체됨!
pi.setActiveTools(["read", "edit", "write", "bash", "codemode", "switch_phase", "apply_release_note"]);
```

> **주의 (`PI-24`)**: `pi.setActiveTools()`는 등록되지 않았거나 `hidden`인 도구 이름을 조용히 무시합니다. 단계 전용 도구는 반드시 시작 시 `defaultActive: false`로 등록해 두고 전환 시점에만 활성 배열에 포함하세요.

---

## TUI 커스터마이징: `ctx.ui`, 58토큰 OKHSL 테마, `keybindings.json` (`PI-29`)

### 1. `ctx.ui` 인터페이스 (TUI와 RPC 양쪽에서 동일 코드로 동작!)

| 분류 | 메서드 | 동작 |
|---|---|---|
| **블로킹 다이얼로그** | `await ctx.ui.confirm(title, msg)`, `await ctx.ui.select(title, options)`, `await ctx.ui.input(title, placeholder?)`, `await ctx.ui.editor(title, prefill?)` | TUI에서는 모달 표시; `--mode rpc`에서는 `extension_ui_request`를 발행하고 클라이언트의 `extension_ui_response`가 올 때까지 `await` 대기 |
| **비블로킹(Fire-and-Forget)** | `ctx.ui.notify(msg, type)`, `ctx.ui.setStatus(key, text)`, `ctx.ui.setWidget(key, lines)` | 상태바·위젯·알림 표시 (RPC에서는 응답 대기 없이 이벤트 프레임 송출) |

### 2. 커스텀 OKHSL 테마와 `--theme` vs `--use-theme` 구분 (`PI-29`)

Pi 테마 JSON(`.pi/themes/seminar-paper.json` 등)은 내장 `light.json`과 동일한 **58개 필수 컬러 토큰**과 OKHSL 변수를 엄격한 JSON Schema(추가 키 불허!)로 검증합니다.

| 플래그 | 역할 | 예시 |
|---|---|---|
| `--theme <path>` | 테마 JSON 파일 또는 디렉터리를 로드 (반복 가능) | `--theme .pi/themes/seminar-paper.json` |
| `--use-theme <name[/name]>` | 시작 시 활성화할 테마 이름을 선택 | `--use-theme seminar-paper` |

> **주의 (`PI-29`)**: 프로젝트 `.pi/themes/seminar-paper.json`은 `--approve`로 자동 발견되므로 `--use-theme seminar-paper`만으로도 선택할 수 있으며, 외부 테마 파일은 `--theme <path> --use-theme <name>`을 함께 지정합니다. 또한 RPC 모드에서는 `ctx.ui.getTheme()`/`setTheme()`이 의도적으로 no-op이며, 테마 스키마 엄격 검증은 대화형 TUI 시작 시 수행됩니다.

### 3. 키바인딩 커스터마이징 (`~/.pi/agent/keybindings.json`)

`app.session.*`, `app.tools.expand`, `tui.altScreen.*` 등 액션의 단축키를 재지정할 수 있으며, 특정 기본 단축키를 끄려면 빈 배열(`[]`)을 할당합니다([PI-29](../../../examples/pi/29-tui-themes-keybindings-and-rpc-ui/)).

```json
// ~/.pi/agent/keybindings.json (PI-29 예시)
{
  "app.session.new": ["ctrl+shift+n"],
  "app.tools.expand": ["ctrl+o"],
  "tui.altScreen.toggle": []
}
```

> **테마 작성 팁**: 커스텀 테마 JSON을 처음부터 쓰기보다 Pi 내장 `light.json`/`dark.json`에서 58개 필수 키 목록을 그대로 복사해 `vars`(OKHSL 변수)와 `colors` 값만 조정하세요. 알 수 없는 추가 키나 누락 토큰이 하나라도 있으면 대화형 TUI 시작 시 스키마 검증 오류가 발생합니다([PI-29](../../../examples/pi/29-tui-themes-keybindings-and-rpc-ui/), [PI-30](../../../examples/pi/30-package-install-lifecycle-and-filtering/)).

---

## Pi Packages: 팀 키트 번들링, CLI 수명주기와 글롭 필터링 (`PI-09` · `PI-30`)

Extension, Skill, Prompt Template, Theme을 하나로 묶어 npm·git·로컬 경로로 배포하는 공식 패키징 규격이 **Pi Package**입니다.

### 1. `package.json` `"pi"` 매니페스트와 `peerDependencies: "*"` 규칙

```json
{
  "name": "@demo/team-ops-kit",
  "version": "1.2.0",
  "keywords": ["pi-package"],
  "peerDependencies": {
    "@earendil-works/pi-coding-agent": "*",
    "typebox": "*"
  },
  "pi": {
    "extensions": ["./extensions"],
    "skills": ["./skills"],
    "prompts": ["./prompts"],
    "themes": ["./themes"]
  }
}
```

- **절대 규칙**: 호스트 런타임이 제공하는 `@earendil-works/pi-coding-agent`, `@earendil-works/pi-ai`, `typebox`는 반드시 **`peerDependencies: "*"`**로 선언하고 `dependencies`에 넣지 마세요. `dependencies`에 넣으면 모듈 중복 설치·인스턴스 분리 경고가 발생합니다.

### 2. CLI 전체 수명주기 (`PI-30`)

```bash
# 프로젝트 로컬(.pi/settings.json)에 설치 (-l 생략 시 전역 ~/.pi/agent/settings.json)
pi install ./team-kit -l --approve
pi install npm:@acme/pi-kit@1.2.0 -l --approve

# 설치된 패키지 목록 확인 (--no-approve 시 프로젝트 로컬 패키지는 표시·로드되지 않음!)
pi list --approve

# 대화형 TUI에서 개별 리소스 on/off 토글 (Tab으로 전역/로컬 전환)
pi config -l

# 제거 (설치 시 상대 경로로 저장되어도 절대 경로로 동일성 판별해 깔끔히 제거됨)
pi remove ./team-kit -l --approve
```

### 3. 객체 형태 리소스 필터링과 "베어 디렉터리 함정" (`PI-09` · `PI-30`)

패키지 안의 deprecated 확장·구버전 스킬·레거시 프롬프트만 끄려면 `.pi/settings.json`의 `packages` 항목을 객체 형태로 바꿔 `!pattern` 제외 규칙을 지정합니다.

```json
{
  "theme": "team-ocean",
  "packages": [
    {
      "source": "../team-kit",
      "extensions": ["extensions/*.ts", "!extensions/deprecated.ts"],
      "skills": ["skills/**", "!skills/legacy-ops/**"],
      "prompts": ["prompts/*.md", "!prompts/legacy-brief.md"],
      "themes": ["themes/*.json"]
    }
  ]
}
```

> **실측 함정 — 매니페스트 디렉터리 표기 vs 설정 필터 글롭 표기 (`PI-30`)**:
> `package.json`의 `"pi"` 매니페스트에서는 `"./extensions"`처럼 디렉터리 루트를 적을 수 있지만, **`.pi/settings.json`의 객체 필터는 발견된 파일 경로에 대해 glob 매칭**을 수행합니다. 따라서 설정 필터에 `"extensions"`(베어 디렉터리)만 적으면 어떤 파일도 매칭되지 않습니다! 반드시 **`"extensions/*.ts"`**, **`"extensions/**"`**, 또는 제외 전용 `["!extensions/deprecated.ts"]` 형태를 사용하세요.

---

## 다음 단계

- [5장: 양방향 RPC 자동화, DIY 서브에이전트, 7계층 캡스톤과 문제 해결](05-automation-and-troubleshooting.md) — `--mode rpc` 제어 루프, RPC Extension UI, `delegate_workers`, TypeScript SDK 임베딩, 전체 트러블슈팅 사전
