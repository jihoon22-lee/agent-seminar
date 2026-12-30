import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

export default function releaseGuardExtension(pi: ExtensionAPI) {
  pi.registerTool({
    name: "kit_release_check",
    label: "Kit Release Check",
    description: "팀 키트 활성 확장 도구: 지정한 릴리스 버전의 배포 준비 상태를 반환한다.",
    parameters: Type.Object({
      version: Type.String({ description: "검증할 릴리스 버전 (예: v1.2.0)" }),
    }),
    async execute(_toolCallId, params) {
      return {
        content: [{ type: "text", text: `KIT-RELEASE-READY:${params.version}` }],
        details: { version: params.version, status: "ready" },
      };
    },
  });
}
