import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

export default function deployInfoExtension(pi: ExtensionAPI) {
  pi.registerTool({
    name: "kit_deploy_info",
    label: "Kit Deploy Info",
    description: "팀 키트 활성 확장 도구: 현재 배포 채널과 유지보수 윈도우를 반환한다.",
    parameters: Type.Object({}),
    async execute() {
      return {
        content: [{ type: "text", text: "KIT-DEPLOY-CHANNEL:stable-eu-west" }],
        details: { channel: "stable-eu-west" },
      };
    },
  });
}
