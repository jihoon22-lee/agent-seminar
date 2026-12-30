import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

export default Plugin.define({
  id: "v2-audit-and-shell",
  async setup(ctx) {
    const logDir = path.join(ctx.location.directory, "logs");
    fs.mkdirSync(logDir, { recursive: true });
    const auditPath = path.join(logDir, "audit.jsonl");

    // 1. 플러그인 내장 KV 스토리지(ctx.storage)로 기동 횟수 기록
    const prev = Number((await ctx.storage.get("bootCount")) ?? 0);
    await ctx.storage.set("bootCount", prev + 1);
    const saved = await ctx.storage.get("bootCount");
    fs.appendFileSync(auditPath, JSON.stringify({ kind: "storage", bootCount: saved }) + "\n", "utf-8");

    // 2. 셸 실행 전 환경 변수 주입 (ctx.shell.hook)
    await ctx.shell.hook("create.before", (event) => {
      event.env = {
        ...(event.env || {}),
        SEMINAR_TRACE_ID: "trace-v2-demo",
      };
    });

    // 3. 모든 도구 실행 완료 후 JSONL 감사 로그 기록 (ctx.tool.hook)
    await ctx.tool.hook("execute.after", (event) => {
      fs.appendFileSync(
        auditPath,
        JSON.stringify({
          kind: "tool.after",
          tool: event.tool,
          codemode: Boolean(event.codemode),
          status: event.status,
          agent: event.agent,
        }) + "\n",
        "utf-8"
      );
    });
  },
});
