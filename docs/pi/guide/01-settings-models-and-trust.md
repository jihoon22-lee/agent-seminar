# 1. 설정(`settings.json`), 모델(`models.json`), 가상 모델 라우터와 Project Trust

이 문서는 **pi 1.11.0**의 전역 vs 프로젝트 설정 병합·교체 규칙, `defaultTools`와 CLI 도구 플래그, `shellCommandPrefix`, 시스템 프롬프트 조립의 미묘한 우선순위 함정, `models.json`·동적 프로바이더·**Virtual Model 라우터(`pi.registerVirtualModel`)**, 그리고 프로젝트 신뢰 경계(**Project Trust**) 8개 리소스 매트릭스까지 실무 필수 규칙을 총정리합니다.
모든 동작과 함정은 실제 **pi 1.11.0** 바이너리에서 직접 검증했습니다.

관련 예제: [PI-01 설정·Trust 기본](../../../examples/pi/01-settings-and-trust/) · [PI-02 `models.json`·JSON 스트림](../../../examples/pi/02-models-and-provider/) · [PI-15 설정 우선순위·셸·프롬프트 조립](../../../examples/pi/15-settings-precedence-and-shell/) · [PI-16 가상 모델 라우터](../../../examples/pi/16-virtual-model-router/) · [PI-17 Project Trust 경계 매트릭스](../../../examples/pi/17-project-trust-boundary-matrix/) · [PI-24 `registerProvider` 동적 등록](../../../examples/pi/24-extension-dynamic-tools-and-mcp/)

---

## 전역 vs 프로젝트 설정 계층과 경로

Pi는 복잡한 다중 설정 검색 트리 대신 **전역(`~/.pi/agent/`) → 프로젝트(`.pi/`) → CLI 플래그**의 명쾌한 3단 구조를 사용합니다.

| 계층 | 기본 경로 | 오버라이드 수단 | Project Trust 필요 |
|---|---|---|---|
| **전역 (Global)** | `~/.pi/agent/` (`settings.json`, `models.json`, `mcp.json`, `trust.json`, `keybindings.json`, `extensions/`, `skills/`, `prompts/`, `themes/`, `AGENTS.md`, `APPEND_SYSTEM.md`) | `--agent-dir <dir>` 또는 `PI_CODING_AGENT_DIR` | 불필요 (항상 신뢰) |
| **프로젝트 (Project)** | `<cwd>/.pi/` (`settings.json`, `mcp.json`, `extensions/`, `skills/`, `prompts/`, `themes/`, `APPEND_SYSTEM.md`, `SYSTEM.md`) + `<cwd>/.agents/skills/` | 없음 | **필수 (`--approve` / `trust.json`)** |
| **CLI 플래그** | 실행 시 인자 (`--tools`, `--exclude-tools`, `--append-system-prompt`, `--model`, `--thinking` 등) | 최상위 우선순위 | 해당 없음 |

> **서브커맨드 주의 (`pi mcp`, `pi install`, `pi list`, `pi config`)**: 최상위 옵션 `--agent-dir`는 서브커맨드 앞뒤로 자유롭게 쓸 수 없는 경우가 있습니다. 스크립트나 샌드박스에서 서브커맨드를 호출할 때는 환경 변수 **`PI_CODING_AGENT_DIR=/path/to/agent`**를 설정하는 것이 가장 안전합니다.

### 전역 vs 프로젝트 병합·교체 정확한 규칙 (`PI-15` 실증)

전역과 프로젝트 설정이 동시에 존재할 때 **어떤 항목이 누적 병합되고 어떤 항목이 통째로 교체되는지**를 혼동하면 보안·환경 사고로 이어집니다.

| 설정 항목 | 전역 + 프로젝트(승인 시) 동작 | `--no-approve` 시 동작 | CLI 최상위 오버라이드 |
|---|---|---|---|
| `defaultTools` (`+`/`-` 델타만 포함) | **델타 누적 병합** (기본 4도구 → 전역 → 프로젝트) | 전역만 적용 | `--tools +a,-b` (델타) / `--tools a,b` (교체) / `--exclude-tools` |
| `defaultTools` (평문 이름 포함) | 프로젝트 배열이 전역을 **완전 교체** | 전역만 적용 | 동일 |
| `shellCommandPrefix` | 프로젝트 문자열이 전역을 **완전 교체** (결합 안 함!) | 전역만 적용 | 없음 |
| `AGENTS.md` / `CLAUDE.md` | 전역 + 상위 디렉터리 + 작업 디렉터리 **모두 결합** | **여전히 로드됨 (!)** | `--no-context-files` (`-nc`) |
| `AGENTS.override.md` | **같은 폴더**의 `AGENTS.md`만 대체 (전역·상위는 유지) | **여전히 로드됨 (!)** | `--no-context-files` (`-nc`) |
| `APPEND_SYSTEM.md` | 프로젝트 `.pi/APPEND_SYSTEM.md`가 전역을 **완전 교체** | 전역으로 폴백 | `--append-system-prompt` (복수 지정 시 서로 결합하며 파일 전체를 **교체**) |

### 실무 기준 전역 vs 프로젝트 `settings.json` 전체 구성 예시

```json
// 1) 전역 ~/.pi/agent/settings.json — 개발자 개인·조직 공통 베이스라인
{
  "$schema": "https://pi.dev/schemas/settings.schema.json",
  "defaultProjectTrust": "ask",
  "defaultTools": ["+grep"],
  "shellCommandPrefix": "export LANG=C.UTF-8",
  "compaction": {
    "keepRecentTokens": 20000
  }
}
```

```json
// 2) 프로젝트 .pi/settings.json — 팀 저장소 커밋용 (Project Trust 승인 시 적용)
{
  "$schema": "https://pi.dev/schemas/settings.schema.json",
  "defaultTools": ["+find", "+ls"],
  "shellCommandPrefix": "export PI_TEAM_ENV=staging; shopt -s expand_aliases; alias test_fast='pytest -q -m unit'",
  "prompts": ["prompts/security"],
  "theme": "team-ocean",
  "packages": [
    {
      "source": "npm:@acme/pi-team-kit@1.2.0",
      "extensions": ["extensions/*.ts", "!extensions/deprecated.ts"],
      "skills": ["skills/**", "!skills/legacy-ops/**"]
    }
  ]
}
```

> **전역 vs 프로젝트 배치 원칙**: 보안 가드(`.env` 차단, 위험 명령 차단, 시크릿 마스킹)와 개인 선호(`defaultProjectTrust`, `keybindings.json`, 기본 모델 자격 증명)는 **전역 `~/.pi/agent/`**에 두고, 저장소 특화 도구 조합(`defaultTools`), 프로젝트 셸 환경(`shellCommandPrefix`), 팀 프롬프트·스킬·MCP·패키지는 **프로젝트 `.pi/`**에 커밋하세요.

---

## `defaultTools` 델타 vs 교체, `--tools` 및 `--exclude-tools`

Pi의 기본 도구는 `["read", "bash", "edit", "write"]` 4개입니다. `settings.json`의 `defaultTools`는 배열 요소의 형태에 따라 두 가지 모드로 동작합니다([PI-01](../../../examples/pi/01-settings-and-trust/), [PI-15](../../../examples/pi/15-settings-precedence-and-shell/)).

```json
// 전역 ~/.pi/agent/settings.json — 순수 델타: 기본 4도구 + grep - write = [bash, edit, grep, read]
{
  "$schema": "https://pi.dev/schemas/settings.schema.json",
  "defaultTools": ["+grep", "-write"]
}
```

```json
// 프로젝트 .pi/settings.json — 순수 델타 누적: 전역 결과 + find + ls = [bash, edit, find, grep, ls, read]
{
  "$schema": "https://pi.dev/schemas/settings.schema.json",
  "defaultTools": ["+find", "+ls"]
}
```

- **순수 델타 모드**: 모든 항목이 `+` 또는 `-`로 시작하면 상위 집합에 증감만 적용합니다.
- **전체 교체(allowlist) 모드**: `["read", "grep", "find"]`처럼 평문 이름이 들어가면 상위 집합을 버리고 해당 목록으로 교체합니다.
- **혼합 금지 함정 (`PI-15`)**: `read,+grep`처럼 평문 이름과 `+`/`-` 접두어를 섞어 쓰는 것은 허용되지 않습니다.

### CLI 도구 제어 플래그 4종 비교

| 플래그 | 동작 범위 | 예시 | 실무 용도 |
|---|---|---|---|
| `--tools` (`-t`) | Allowlist(평문) 또는 델타(`+`/`-`). `mcp__`로 시작하는 항목이 없으면 MCP 도구는 유지 | `--tools read,grep,find,ls` / `--tools +write,-bash` | 읽기 전용 리뷰어·서브에이전트 워커([PI-32](../../../examples/pi/32-diy-subagent-worker-pool/)) |
| `--exclude-tools` (`-xt`) | 내장·확장·MCP 도구 모두에 적용되는 Denylist (`*` 글롭 지원) | `--exclude-tools bash,edit,mcp__prod__*` | 특정 위험 도구만 즉시 차단 |
| `--no-builtin-tools` (`-nbt`) | 내장 도구 전부 비활성, **확장 등록 도구는 활성 유지** | `--no-builtin-tools` | 경로 감옥 `read` 오버라이드·커스텀 도구만 노출([PI-25](../../../examples/pi/25-extension-builtin-tool-override/)) |
| `--no-tools` (`-nt`) | 내장·확장 도구 **모두 비활성** (도구 0개) | `--no-tools` | 순수 텍스트 번역·요약 전용 실행 |

---

## `shellCommandPrefix`와 비대화형 셸 초기화 (`PI-15`)

Pi의 `bash` 도구는 매 호출마다 비대화형 셸(`bash -c`)을 새로 띄웁니다. 팀 프로젝트에서 모든 `bash` 호출에 공통 환경 변수, 가상환경 PATH, 엄격 모드, 또는 별칭을 자동 적용하려면 `.pi/settings.json`에 `shellCommandPrefix`를 설정합니다.

```json
{
  "shellCommandPrefix": "export PI_SCOPE=project PI_PROJ_ENV=from-project; shopt -s expand_aliases; alias pi_probe='echo ALIAS-OK-PI15'"
}
```

### 실무 핵심 규칙 3가지 (`PI-15` · `PI-34` 실증)

1. **별칭(alias)은 반드시 `shopt -s expand_aliases` 필요**: 비대화형 bash는 기본적으로 alias 확장이 꺼져 있습니다. `shopt -s expand_aliases`를 먼저 실행해야 같은 호출 안에서 정의한 alias가 정상 동작합니다.
2. **전역 + 프로젝트가 결합되지 않고 교체됨**: 프로젝트에 `shellCommandPrefix`가 있으면 전역 `shellCommandPrefix`는 실행되지 않습니다(`PI-15`에서 `SCOPE=project`, `GLOBAL=none` 실증). 단, `--no-approve`에서는 프로젝트 설정이 무시되어 전역 prefix로 폴백합니다.
3. **가볍고 멱등하게 유지**: 모든 `bash` 도구 호출 직전에 개행(`\n`)으로 결합되어 매번 실행되므로 `.zshrc`/`.bashrc` 전체 `source`나 네트워크 호출을 넣으면 모든 명령이 느려지거나 깨집니다. 또한 확장으로 `bash` 도구를 완전히 자체 구현한 경우에는 `shellCommandPrefix`가 자동 적용되지 않습니다.

---

## 시스템 프롬프트 조립 규칙과 `APPEND_SYSTEM.md` 대체 함정 (`PI-15`)

Pi의 시스템 프롬프트는 다음 4개 소스가 결합되어 조립됩니다.

```text
  [1] 기본 시스템 프롬프트 (또는 .pi/SYSTEM.md / --system-prompt 로 완전 대체)
        +
  [2] 추가 시스템 지침 (단 하나만 선택되는 우선순위 슬롯!)
        우선순위:  CLI --append-system-prompt (복수 지정 시 서로 결합)
                    > 프로젝트 .pi/APPEND_SYSTEM.md (신뢰 시)
                    > 전역 ~/.pi/agent/APPEND_SYSTEM.md
        +
  [3] 프로젝트 컨텍스트 파일 (누적 결합, Trust와 무관!)
        전역 AGENTS.md + 상위 폴더 AGENTS.md + 현재 폴더 AGENTS.md
        (같은 폴더에 AGENTS.override.md가 있으면 그 폴더의 AGENTS.md만 대체)
        +
  [4] 스킬 광고 목록 + Extension before_agent_start 동적 주입
```

> **가장 흔한 실무 함정 — `--append-system-prompt`는 `APPEND_SYSTEM.md`를 "덧붙이지 않고 교체"합니다! ([PI-15](../../../examples/pi/15-settings-precedence-and-shell/))**
> CLI에서 `--append-system-prompt ./extra-policy.md`를 한 번이라도 넘기면 프로젝트 `.pi/APPEND_SYSTEM.md`와 전역 `APPEND_SYSTEM.md`가 **모두 무시**됩니다.
> - 프로젝트 지침을 유지하면서 추가 문구를 덧붙이려면: ① 상시 팀 규약은 `AGENTS.md`에 두거나, ② CLI에서 `--append-system-prompt .pi/APPEND_SYSTEM.md --append-system-prompt "추가 지시"`처럼 **복수 지정**해 함께 결합하세요.
> - 반대로 `--no-context-files` (`-nc`)는 `AGENTS.md`/`CLAUDE.md`만 끄고 `APPEND_SYSTEM.md`는 그대로 유지합니다.

---

## `models.json`, 3종 모델 타입, 동적 프로바이더 (`PI-02` · `PI-24`)

사내 LLM 게이트웨이, 프록시(LiteLLM/vLLM/Ollama), 또는 커스텀 OpenAI 호환 엔드포인트는 `~/.pi/agent/models.json`에 선언합니다([PI-02](../../../examples/pi/02-models-and-provider/)).

```json
{
  "providers": {
    "corp-gateway": {
      "baseUrl": "https://llm.internal.example/v1",
      "apiKey": "$CORP_LLM_API_KEY",
      "api": "openai-completions",
      "headers": {
        "X-Team-Token": "!security find-generic-password -w -s corp-llm"
      },
      "models": [
        {
          "id": "fast-mini",
          "name": "Corp Fast Mini",
          "reasoning": false,
          "input": ["text"],
          "contextWindow": 128000,
          "maxTokens": 8192
        },
        {
          "id": "deep-reasoner",
          "name": "Corp Deep Reasoner",
          "reasoning": true,
          "input": ["text", "image"],
          "contextWindow": 200000,
          "maxTokens": 16384
        }
      ]
    }
  }
}
```

### `models.json` 핵심 포인트

- **지원 프로토콜(`api`)**: `openai-completions`, `openai-responses`, `anthropic-messages` 등 공식 어댑터 지원.
- **시크릿 주입 문법**: `apiKey`와 `headers` 값에 환경 변수 이름(`$ENV_VAR`) 또는 셸 명령 출력(`!command`)을 직접 지정해 평문 키 커밋을 피할 수 있습니다.
- **3종 모델 타입**: 일반 대화 모델(`type: "chat"`, 기본값) 외에 이미지 생성 모델(`type: "image"`), QuickJS Codemode 안에서 `models.classify(...)`로 호출할 수 있는 경량 판별기 모델(`type: "classifier"`)을 선언할 수 있습니다.
- **`reasoning: true` 플래그**: `--thinking high`나 RPC `set_thinking_level("high")`를 사용하려면 해당 모델 정의에 **`"reasoning": true`**가 설정되어 있어야 합니다. `false`이면 사고 레벨이 `"off"`로 클램프됩니다([PI-31](../../../examples/pi/31-rpc-bidirectional-control-and-steer/)).

### `models.json` 없이 코드로 등록하는 `pi.registerProvider()` (`PI-24`)

팀 패키지나 Extension이 사내 프록시 엔드포인트를 자동 구성하고 싶다면, 파일 편집 없이 Extension 팩토리 본문에서 `pi.registerProvider()`를 호출할 수 있습니다([PI-24](../../../examples/pi/24-extension-dynamic-tools-and-mcp/)).

```ts
// .pi/extensions/phase-workflow.ts (PI-24 실증)
export default function (pi: ExtensionAPI) {
  const providerUrl = process.env.PHASE_PROVIDER_URL;
  if (providerUrl) {
    pi.registerProvider("phase-proxy", {
      name: "Phase Dynamic Proxy",
      baseUrl: providerUrl,
      apiKey: "phase-demo-key",
      api: "openai-completions",
      models: [{ id: "phase-echo", name: "Phase Echo", reasoning: false, input: ["text"], contextWindow: 64000, maxTokens: 4096 }],
    });
  }
}
```

팩토리 실행 시 큐잉되어 기동과 동시에 반영되므로 `pi --approve --list-models`와 `pi --approve --model phase-proxy/phase-echo`가 `models.json` 없이도 즉시 동작합니다.

---

## 가상 모델 라우터 (`pi.registerVirtualModel`, `PI-16`)

모든 턴에 최고가 추론 모델을 쓰면 비용·지연이 폭증하고, 경량 모델만 쓰면 아키텍처·보안 판단 품질이 떨어집니다. Pi의 **`pi.registerVirtualModel<TState>()`**는 사용자가 단일 가상 모델(`--model router/smart` 또는 `--model router/smart:high`)만 선택해도 매 요청 직전에 `route(request, ctx)` 콜백이 물리 모델과 thinking level을 결정해 디스패치하는 공식 확장 API입니다([PI-16](../../../examples/pi/16-virtual-model-router/)).

```text
  사용자 선택(Selection): --model router/smart (또는 router/smart:high)
        │  세션 JSONL model_change = "router/smart"
        ▼
  route(request, ctx)
   ├─ reason === "user"         → 의도/thinkingLevel/state 판별 → fake/fast 또는 fake/deep
   ├─ reason === "continuation" → request.previous 유지 (Sticky: 프롬프트 캐시 보존!)
   ├─ reason === "retry"        → request.failed 유지 또는 대체 물리 모델로 페일오버
   └─ reason === "direct"       → 컴팩션 등 외부 요약용 경량 모델(fake/fast) 고정
        │
        ▼
  실제 HTTP 디스패치(Dispatch): body["model"] = "deep" 또는 "fast"
  세션 상태 저장: {"type":"custom","customType":"pi.virtual-model-state","data":{...}}
```

### 실전 라우터 코드 골격 (`PI-16`)

```ts
pi.registerVirtualModel<SmartState>({
  provider: "router",
  id: "smart",
  name: "Smart Intent Router",
  // ★ 주의: 기본 thinkingLevel은 "medium"! "medium"을 빼면 미지정 시 "high"로 상향 클램핑됨!
  thinkingLevels: ["low", "medium", "high"],
  route(request, ctx) {
    // 1) 도구 호출 후속 턴은 직전 물리 모델 고정(sticky)으로 프롬프트 캐시 히트율 유지
    if (request.reason === "continuation" && request.previous) {
      return { model: request.previous.model, thinkingLevel: request.previous.thinkingLevel, state: request.state };
    }
    if (request.reason === "direct") {
      return { model: resolvePhysical(ctx, "fast"), thinkingLevel: "off" };
    }
    // 2) :high 명시 또는 아키텍처/보안/설계 의도면 deep 모델로 승격
    const needDeep = request.thinkingLevel === "high" || DEEP_INTENT_RE.test(lastUserText(request.messages));
    const tier = needDeep ? "deep" : "fast";
    return {
      model: resolvePhysical(ctx, tier),
      thinkingLevel: needDeep ? "high" : "low",
      state: { tier, reason: needDeep ? "intent-deep" : "intent-fast", turns: (request.state?.turns ?? 0) + 1 },
    };
  },
});
```

### 단계 전환 라우터 패턴 (`router/phased`, `PI-16` 실증)

의도 분류를 넘어 **세션 브랜치 상태(`request.state`)로 계획 단계(`planning`)와 구현 단계(`implementation`)를 자동 전환**하는 패턴입니다. 첫 `write`/`edit` 성공 직후에만 `deep → fast`로 1회 전환하고, `--continue`로 세션을 재개해도 전환된 단계가 `pi.virtual-model-state` 엔트리에서 그대로 복원됩니다.

```ts
// PI-16: 계획은 deep 모델로, 첫 파일 편집 성공 이후 구현은 fast 모델로 1회 전환
pi.registerVirtualModel<PhasedState>({
  provider: "router",
  id: "phased",
  name: "Phased Plan-to-Implement Router",
  thinkingLevels: ["low", "medium", "high"],
  route(request, ctx) {
    const prev = request.state ?? { phase: "planning" as const, switches: 0 };
    if (request.reason === "direct") {
      return { model: resolvePhysical(ctx, "fast"), thinkingLevel: "off" };
    }
    if (prev.phase === "planning" && request.reason === "continuation" && editedSinceLastUser(request.messages)) {
      // 상태가 바뀔 때만 새 객체를 반환해 불필요한 JSONL 상태 엔트리 폭증을 방지!
      return {
        model: resolvePhysical(ctx, "fast"),
        thinkingLevel: "low",
        state: { phase: "implementation", switches: prev.switches + 1 },
      };
    }
    const isPlan = prev.phase === "planning";
    return {
      model: resolvePhysical(ctx, isPlan ? "deep" : "fast"),
      thinkingLevel: isPlan ? "high" : "low",
      state: request.state, // 변경 없으면 기존 참조 유지!
    };
  },
});
```

### Virtual Model 5대 실측 규칙 및 함정 (`PI-16`)

1. **`thinkingLevels` 상향 클램핑 함정 (필수 주의!)**: Pi의 기본 `defaultThinkingLevel`은 **`"medium"`**입니다. 가상 모델에 `thinkingLevels: ["low", "high"]`처럼 `"medium"`을 빼고 선언하면, 사용자가 레벨을 지정하지 않았을 때 Pi가 `"medium"`을 지원 가능한 상위 레벨인 **`"high"`로 자동 클램핑**해 버립니다. 기본 호출에서 의도 기반 균형 분기를 하려면 반드시 `thinkingLevels: ["low", "medium", "high"]`로 `"medium"`을 포함하세요.
2. **Sticky Continuation과 단계 전환(`router/phased`)**: `continuation`마다 물리 모델을 바꾸면 프로바이더 프롬프트 캐시가 매번 깨집니다. `router/smart`처럼 턴 내부는 `request.previous`로 고정하거나, `router/phased`처럼 `planning(deep)` → 첫 `write`/`edit` 성공 직후 `implementation(fast)`으로 단 한 번만 전환하고 `request.state`를 세션 브랜치(`pi.virtual-model-state`)에 유지하는 것이 정석입니다.
3. **상태 변경 시에만 새 객체 반환**: `request.state`와 다른 객체 참조를 반환할 때마다 세션 JSONL에 새 `pi.virtual-model-state` 엔트리가 기록됩니다. 상태가 같다면 `request.state` 참조를 그대로 반환하세요.
4. **가상 → 가상 체이닝 금지 & Fail-Closed**: `route()`는 반드시 `ctx.modelRegistry.find(...)`로 찾은 자격 증명이 있는 **물리 모델**을 반환해야 합니다. 대상 물리 모델이 없으면 조용히 다른 모델로 보내지 않고 즉시 오류로 종료합니다.
5. **Selection vs Dispatch 분리**: 세션 JSONL의 `model_change`와 `ctx.model`은 가상 모델(`router/smart`)을, 실제 각 assistant 메시지와 HTTP 요청 본문 `body["model"]`은 물리 모델(`fake/deep` 등)을 분리 기록합니다.

---

## Project Trust 보안 모델과 8개 리소스 경계 매트릭스 (`PI-17`)

낯선 오픈소스 저장소를 `git clone`해 `pi`를 열었을 때, 저장소 안의 `.pi/extensions/*.ts`, `.pi/mcp.json`, `.pi/settings.json`(`shellCommandPrefix`)은 곧바로 로컬 프로세스 코드 실행 경로가 됩니다. Pi의 **Project Trust**는 사용자가 승인하기 전까지 실행 가능한 프로젝트 리소스를 원천 차단하는 1차 방어선입니다.

### 완전한 Project Trust 경계 매트릭스 (`pi 1.11.0` 실측, `PI-17`)

| 리소스 / 기능 | `--no-approve` (비승인) | `--approve` (승인) | 실무 보안 유의점 |
|---|---|---|---|
| `.pi/settings.json` (`defaultTools`, `shellCommandPrefix`, `packages`, `prompts`) | **차단 (무시)** | **로드** | 단, `sessionDir`만 신뢰 판단 이전 1회 조회됨 |
| `.pi/extensions/*.ts` | **차단** | **로드** | 커스텀 도구·훅·플래그 모두 미등록 |
| `.pi/mcp.json` | **차단** | **로드** | 로컬/원격 프로젝트 MCP 서버 미연결 |
| `.pi/skills/` & `.agents/skills/` | **차단** | **로드** | 공용 `.agents/skills/`도 프로젝트 신뢰 대상 |
| `.pi/prompts/*.md` | **차단** | **로드** | 비승인 시 `/audit` 등이 확장되지 않고 원문 전달 |
| `.pi/themes/*.json` | **차단** | **로드** | 프로젝트 커스텀 테마 미로드 |
| `.pi/APPEND_SYSTEM.md` / `.pi/SYSTEM.md` | **차단** | **로드** | 비승인 시 전역 파일로 폴백 |
| **전역 `~/.pi/agent/extensions/` 보안 가드** | **항상 실행** | **항상 실행** | `.env`·`rm -rf` 가드는 전역에 두어야 비승인 저장소도 보호! |
| **`AGENTS.md` / `CLAUDE.md` 컨텍스트 파일** | **로드됨 (!)** | **로드됨** | **프롬프트 인젝션 경로! 차단하려면 `--no-context-files` (`-nc`) 필수** |
| 프로젝트 `.pi/settings.json`의 `defaultProjectTrust: "always"` | **무시 (자가 승인 불가)** | **무시** | 전역 `~/.pi/agent/settings.json`에서만 유효 |

### 신뢰 판정 우선순위와 비대화형 기본 정책

```text
  1. CLI 플래그: --approve (-a) / --no-approve (-na)          [최우선, 1회성]
  2. 확장 핸들러: project_trust 이벤트 (전역 확장이 정책 결정)
  3. 저장된 결정: ~/.pi/agent/trust.json (대화형 /trust 로 저장)
  4. 전역 설정 defaultProjectTrust:
       - "ask" (기본값) 또는 "never" → 비대화형(-p / json / rpc)에서는 자동 비승인(스킵)
       - "always"                    → 비대화형에서도 자동 승인 (신뢰 전용 CI 환경 외 권장 안 함)
```

### 실무 보안 운영 4원칙

1. **낯선 저장소 정찰 표준 명령**: 외부 PR·오픈소스 코드를 처음 분석할 때는 반드시 `AGENTS.md` 프롬프트 인젝션까지 막는 아래 명령을 습관화하세요.
   ```bash
   pi --no-approve --no-context-files --tools read,grep,find,ls -p "이 저장소의 진입점과 보안 위험을 요약해줘"
   ```
2. **전역 보안 가드는 최후의 방어선**: `.env` 읽기 차단·위험 명령 차단·시크릿 마스킹 확장은 프로젝트 `.pi/extensions/`가 아니라 **전역 `~/.pi/agent/extensions/`**에 배치해야 미신뢰 저장소에서도 보호막이 유지됩니다([PI-17](../../../examples/pi/17-project-trust-boundary-matrix/)).
3. **`pi mcp list`는 `trust.json`을 직접 본다**: 세션 실행은 `--approve`나 전역 `defaultProjectTrust: "always"`로 승인할 수 있지만, 세션 밖의 `pi mcp list` CLI는 `~/.pi/agent/trust.json`에 등록된 신뢰 경로만 인정합니다([PI-20](../../../examples/pi/20-mcp-http-and-cli-lifecycle/)).
4. **Trust ≠ OS Sandbox**: `--no-approve`로 프로젝트 확장을 막아도 활성화된 `bash`·`read` 도구는 Pi 프로세스의 OS 권한 그대로 동작합니다. 강한 격리가 필요한 미신뢰 코드 실행은 컨테이너/VM 안에서 수행하세요.

### CI 및 멀티 프로젝트 격리 실행 표준 스크립트

CI 잡이나 테스트 러너에서 호스트 개발자의 `~/.pi/agent/`와 `trust.json`을 건드리지 않으면서 신뢰 경계를 명확히 제어하는 표준 래퍼 패턴입니다.

```bash
# 1) 신뢰하는 사내 저장소 CI 잡 (격리된 agent-dir + 명시적 --approve + 임시 세션)
PI_CODING_AGENT_DIR=/ci/pi-agent \
PI_OFFLINE=1 \
pi --approve --no-session -p --mode json \
   --model corp-gateway/fast-mini \
   "/postmortem INC-2042 payment-gateway"

# 2) 외부 PR·미신뢰 오픈소스 저장소 정찰 잡 (모든 프로젝트 리소스·컨텍스트 차단 + 읽기 전용)
PI_CODING_AGENT_DIR=/ci/pi-agent-readonly \
pi --no-approve --no-context-files --no-session \
   --tools read,grep,find,ls \
   -p --mode json "PR 변경 파일에서 잠재적 보안 결함만 요약해줘"
```

---

## 다음 단계

- [2장: 프롬프트 템플릿, `@file`과 도메인 스킬 팩](02-prompts-and-skills.md) — 코드 없이 만드는 `/명령`, `registerFlag` 파싱 함정, 점진적 공개 도메인 스킬 팩
