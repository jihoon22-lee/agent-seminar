import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import fs from "node:fs";
import path from "node:path";

export default function dynamicMcpExtension(pi: ExtensionAPI) {
  const serverScript = path.resolve(process.cwd(), "../05-mcp-exposure-modes/catalog_mcp.py");
  const traceFile = path.join(process.cwd(), "logs", "codemode-trace.jsonl");

  // 1. .pi/mcp.json 없이 Extension 코드에서 동적으로 MCP 서버 등록
  pi.registerMcpServer("dyn_catalog", {
    command: "python3",
    args: [serverScript],
    exposure: "codemode",
    description: "Extension이 런타임에 동적 등록한 카탈로그 MCP 서버",
  });

  // 2. codemode 스크립트 내부에서 발생한 MCP 호출은 parentToolCallId를 달고 tool_call을 통과한다!
  pi.on("tool_call", async (event: any) => {
    fs.mkdirSync(path.dirname(traceFile), { recursive: true });
    fs.appendFileSync(
      traceFile,
      JSON.stringify({
        toolName: event.toolName,
        parentToolCallId: event.parentToolCallId ?? null,
      }) + "\n",
      "utf-8"
    );
  });
}
