import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

export default function legacyExt(pi: ExtensionAPI) {
  pi.registerTool({
    name: "kit_legacy",
    label: "Kit Legacy",
    description: "패키지 필터로 제외되어야 하는 레거시 도구.",
    parameters: Type.Object({}),
    async execute() {
      return { content: [{ type: "text", text: "LEGACY" }], details: {} };
    },
  });
}
