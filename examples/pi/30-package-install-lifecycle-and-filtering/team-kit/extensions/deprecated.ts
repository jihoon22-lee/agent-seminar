import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

export default function deprecatedExtension(pi: ExtensionAPI) {
  pi.registerTool({
    name: "kit_deprecated_ping",
    label: "Kit Deprecated Ping",
    description: "구버전 레거시 도구 — !extensions/deprecated.ts 필터로 제외되어야 한다.",
    parameters: Type.Object({}),
    async execute() {
      return {
        content: [{ type: "text", text: "DEPRECATED-SHOULD-NOT-LOAD" }],
        details: { deprecated: true },
      };
    },
  });
}
