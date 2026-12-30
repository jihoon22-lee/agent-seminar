import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

export default function activeExt(pi: ExtensionAPI) {
  pi.registerTool({
    name: "kit_ping",
    label: "Kit Ping",
    description: "팀 키트 패키지가 정상 로드되었는지 확인한다.",
    parameters: Type.Object({}),
    async execute() {
      return { content: [{ type: "text", text: "KIT-ACTIVE-OK" }], details: {} };
    },
  });
}
