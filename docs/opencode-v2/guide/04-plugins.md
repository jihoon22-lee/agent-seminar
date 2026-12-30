# 4. 플러그인 v2: `Plugin.define`과 26개 `ctx` 네임스페이스

기준 버전: **opencode v2.6.7** · 관련 예제: [V2-07](../../../examples/opencode-v2/07-plugin-define-guard/), [V2-08](../../../examples/opencode-v2/08-plugin-audit-shell/), [V2-09](../../../examples/opencode-v2/09-plugin-policy-events/), [V2-10](../../../examples/opencode-v2/10-combined-team-platform/), [V2-11](../../../examples/opencode-v2/11-plugin-custom-tool/), [V2-12](../../../examples/opencode-v2/12-plugin-output-redaction/), [V2-14](../../../examples/opencode-v2/14-plugin-dynamic-transform/)

## v1에서 가장 크게 달라진 곳

OpenCode v2 플러그인은 v1과 **의도적으로 비호환**입니다. 대신 런타임에 `@opencode/plugin`이 내장되어 **별도 npm 설치나 폐쇄망 기동 지연이 사라졌고**, 26개의 구조화된 `ctx` API를 제공합니다.

```ts
import { Plugin } from "@opencode/plugin";

export default Plugin.define({
  id: "my-v2-guard",
  async setup(ctx) {
    // 1. 도구 실행 전 차단 / 수정 (v2 read/write/edit 인자는 path)
    await ctx.tool.hook("execute.before", (event) => {
      if (event.tool === "read" && String((event.input as any)?.path || "").endsWith(".env")) {
        throw new Error("[guard] .env 접근 금지 — .env.example을 사용하세요.");
      }
    });

    // 2. 도구 실행 후 감사 로그 (Code Mode 내부 MCP 호출도 캡처됨!)
    await ctx.tool.hook("execute.after", (event) => {
      // event: { tool, info, codemode, sessionID, agent, messageID, id, input, status, result }
    });
  },
});
```

## 핵심 `ctx` 네임스페이스 (v2.6.7 실증 기준)

| 네임스페이스 | 주요 메서드 | 용도 |
|---|---|---|
| `ctx.tool` | `hook("execute.before" \| "execute.after")`, `transform`, `list`, `reload` | 도구 차단·감사·가공·커스텀 도구 등록 |
| `ctx.shell` | `hook("create.before")` | 셸 실행 전 `command`, `cwd`, `env`, `timeout` 수정/주입 |
| `ctx.permission` | `hook("evaluate")`, `list`, `get`, `reply`, `assert` | 권한 평가 시점에 동적으로 `event.effect`를 `"deny"` 등으로 변경 |
| `ctx.session` | `hook("compaction", ...)`, `list`, `create`, `prompt`, `compact`, `instructions` | 세션 제어 및 컨텍스트 압축 훅 |
| `ctx.storage` | `get`, `set`, `remove`, `scan` | 플러그인 전용 영속 KV 저장소 |
| `ctx.event` | `subscribe` | 서버 전역 이벤트 스트림 구독 |
| `ctx.location` | `directory`, `workspaceID`, `project` | 현재 프로젝트 경로 및 메타데이터 |
| `ctx.skill` / `ctx.mcp` / `ctx.agent` / `ctx.worktree` | `list`, `transform`, `reload` 등 | 하네스 리소스 프로그래밍 제어 |

## 중요한 실무 포인트

- **Code Mode 내부 호출도 `tool.hook`을 탄다**: 모델이 `execute` 안에서 `tools.tickets.list_open(...)`을 부르면 `execute.after`와 `permission.evaluate`가 바깥 `execute`뿐 아니라 안쪽 `tickets_list_open`에도 모두 호출됩니다(V2-10에서 확인). 보안 가드가 Code Mode로 우회되지 않습니다!
- **패키지 플러그인 관리 & 자동 업데이트**:
  ```bash
  opencode plugin add @acme/opencode-plugin
  opencode plugin list --builtin
  opencode plugin check
  opencode plugin update
  ```
  `opencode.jsonc`의 `"plugins"` 배열에 `name@^1.2.0` 같은 Semver/Git 버전을 적으면 시작 시 및 24시간마다 업데이트를 확인하고, 새 버전 로드 실패 시 자동 롤백합니다.
