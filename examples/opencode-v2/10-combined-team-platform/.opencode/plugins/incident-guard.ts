import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

export default Plugin.define({
  id: "v2-incident-guard",
  async setup(ctx) {
    const root = path.resolve(ctx.location.directory);
    const reportsDir = path.join(root, "reports");
    const logDir = path.join(root, "logs");
    fs.mkdirSync(logDir, { recursive: true });
    const auditFile = path.join(logDir, "incident-audit.jsonl");

    // 1. 쓰기 범위 제한: reports/ 바깥에 파일 쓰기 금지 (v2 write/edit 인자는 path)
    await ctx.tool.hook("execute.before", (event) => {
      if (event.tool === "write" || event.tool === "edit") {
        const target = path.resolve(root, String((event.input as any)?.path || (event.input as any)?.filePath || ""));
        if (!target.startsWith(reportsDir + path.sep)) {
          throw new Error("[incident-guard] 보고서는 reports/ 폴더 안에만 저장할 수 있습니다.");
        }
      }
    });

    // 2. 모든 도구 실행(Code Mode 내부 MCP 호출 포함) 감사 로그
    await ctx.tool.hook("execute.after", (event) => {
      fs.appendFileSync(
        auditFile,
        JSON.stringify({ tool: event.tool, codemode: Boolean(event.codemode), status: event.status }) + "\n",
        "utf-8"
      );
    });
  },
});
