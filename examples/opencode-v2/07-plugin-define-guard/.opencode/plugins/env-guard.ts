import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

const ENV_FILE_RE = /(?:^|[\\/])\.env(?:\.(?!example\b|sample\b|template\b)[\w.-]+)?$/i;
const SHELL_ENV_RE = /(?:cat|head|tail|less|more|grep|awk|sed|bat|python3?|node)\b[^\n]*\.env(?:\.(?!example\b|sample\b|template\b)[\w.-]+)?(?:\s|$|["';|&])/i;

function checkViolation(tool: string, input: Record<string, any> | undefined): string | null {
  if (!input) return null;
  if (tool === "read" || tool === "edit" || tool === "write") {
    const fp = String(input.filePath || input.path || "");
    if (ENV_FILE_RE.test(fp)) return `${tool} 도구로 비밀 파일(${path.basename(fp)}) 접근`;
  }
  if (tool === "shell") {
    const cmd = String(input.command || "");
    if (SHELL_ENV_RE.test(cmd)) return `shell 명령으로 .env 접근: ${cmd}`;
  }
  return null;
}

export default Plugin.define({
  id: "v2-env-guard",
  async setup(ctx) {
    const logDir = path.join(ctx.location.directory, "logs");
    fs.mkdirSync(logDir, { recursive: true });
    const logPath = path.join(logDir, "env-guard.log");
    fs.appendFileSync(logPath, "LOADED v2-env-guard\n", "utf-8");

    await ctx.tool.hook("execute.before", (event) => {
      const reason = checkViolation(event.tool, event.input as Record<string, any>);
      if (!reason) return;
      fs.appendFileSync(logPath, `BLOCKED ${event.tool} :: ${reason}\n`, "utf-8");
      throw new Error(
        `[v2-env-guard] .env 파일은 비밀 값이 들어 있어 읽거나 수정할 수 없습니다 (${reason}). ` +
        `변수 이름과 형식이 필요하면 .env.example 파일을 읽으세요.`
      );
    });
  },
});
