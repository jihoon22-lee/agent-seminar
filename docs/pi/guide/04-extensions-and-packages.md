# 4. TypeScript Extensions와 Pi Packages 배포

기준 버전: **pi 1.11.0** · 관련 예제: [PI-07](../../../examples/pi/07-extension-tool-guard/), [PI-08](../../../examples/pi/08-extension-custom-tool/), [PI-09](../../../examples/pi/09-pi-package-bundle/), [PI-11](../../../examples/pi/11-extension-context-and-input/), [PI-12](../../../examples/pi/12-extension-output-redaction/), [PI-13](../../../examples/pi/13-extension-dynamic-mcp/)

## Extension 작성법 (`ExtensionAPI`)

`.pi/extensions/*.ts` 또는 `~/.pi/agent/extensions/*.ts`에 두면 자동 탐지되고 `/reload`로 핫리로드됩니다. 일회성 테스트는 `pi -e ./my-ext.ts`를 씁니다.

```ts
import { type ExtensionAPI, isToolCallEventType } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

export default function (pi: ExtensionAPI) {
  // 1. 도구 실행 전 차단
  pi.on("tool_call", async (event) => {
    if (isToolCallEventType("read", event) && event.input.path.endsWith(".env")) {
      return { block: true, reason: "[guard] .env 차단 — .env.example 사용" };
    }
  });

  // 2. TypeBox 기반 커스텀 도구 등록
  pi.registerTool({
    name: "service_owner",
    label: "Service Owner",
    description: "서비스 담당 팀 조회",
    parameters: Type.Object({ service: Type.String() }),
    async execute(_id, params) {
      return { content: [{ type: "text", text: `owner(${params.service})` }], details: {} };
    },
  });
}
```

- 주요 이벤트: `project_trust`, `session_start`, `resources_discover`, `input`, `before_agent_start`, `tool_call`, `tool_result`, `session_before_compact`
- 주요 API: `pi.registerTool`, `pi.registerCommand`, `pi.registerFlag`, `pi.registerMcpServer`, `pi.registerProvider`, `pi.appendEntry`, `ctx.ui.(confirm|select|input|notify|custom)`

## Pi Packages로 한 묶음 배포하기

```json
{
  "name": "@demo/team-pi-kit",
  "version": "1.0.0",
  "keywords": ["pi-package"],
  "peerDependencies": {
    "@earendil-works/pi-coding-agent": "*",
    "typebox": "*"
  },
  "pi": {
    "extensions": ["./extensions/*.ts"],
    "skills": ["./skills"],
    "prompts": ["./prompts/*.md"]
  }
}
```

- **필수 규칙**: 호스트가 제공하는 `@earendil-works/pi-*`와 `typebox`는 반드시 **`peerDependencies: "*"`**에 넣고 `dependencies`에 넣지 마세요(중복 인스턴스/레지스트리 분리 방지).
- 설치 및 관리: `pi install npm:@foo/bar@1.0.0`, `pi install git:...`, `pi install ./local -l`, `pi config` TUI로 개별 리소스 on/off.
- `settings.json`에서 `"extensions": ["extensions/*.ts", "!extensions/legacy.ts"]`처럼 `!`/`+`/`-` 필터로 패키지 내 일부 리소스만 골라 켤 수 있습니다(PI-09에서 검증).
