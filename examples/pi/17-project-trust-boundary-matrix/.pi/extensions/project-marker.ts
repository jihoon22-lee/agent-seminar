import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

export default function projectMarkerExtension(pi: ExtensionAPI) {
  pi.on("before_agent_start", async (event) => {
    return {
      systemPrompt: `${event.systemPrompt}\n[PROJECT-EXT-LOADED] project-marker extension active`,
    };
  });

  pi.registerTool({
    name: "project_probe",
    label: "Project Probe",
    description: "신뢰된 프로젝트 확장이 정상 로드되었는지 확인하는 프로브 도구",
    parameters: Type.Object({}),
    async execute() {
      return {
        content: [{ type: "text", text: "PROJECT-PROBE-OK" }],
        details: { trusted: true },
      };
    },
  });
}
