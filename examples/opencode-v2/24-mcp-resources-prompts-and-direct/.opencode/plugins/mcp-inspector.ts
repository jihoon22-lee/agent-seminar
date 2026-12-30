import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

/**
 * MCP_INSPECT_FILE 환경 변수가 설정된 경우에만 동작하는 관측용 플러그인.
 * - ctx.mcp.list()로 서버 상태(connected / disabled)를 기록
 * - ctx.command.list()로 MCP 프롬프트가 <server>:<prompt> 명령으로 등록됐는지 기록
 * - TRIGGER_PROMPT_CMD=1이면 격리된 archived 세션에 ctx.session.command()로
 *   runbooks:incident-report(인자 INC-4242)를 실행해 prompts/get 실제 인자 전달을 검증
 */
export default Plugin.define({
  id: "v2-24-mcp-inspector",
  async setup(ctx: any) {
    const outPath = process.env.MCP_INSPECT_FILE;
    if (!outPath) return;

    let inspected = false;
    await ctx.tool.hook("execute.after", async (ev: any) => {
      if (inspected) return;
      if (process.env.TRIGGER_PROMPT_CMD === "1") {
        // 마지막 리소스 읽기 도구 호출 직후에 프롬프트 명령을 실행해 FakeLLM 스크립트 순서를 결정적으로 유지
        if (ev?.tool !== "execute" || !String(ev?.input?.code || "").includes("read_mcp_resource")) {
          return;
        }
      }
      inspected = true;

      const mcpRes = await ctx.mcp.list();
      const cmdRes = await ctx.command.list();
      const snapshot: Record<string, unknown> = {
        mcp: mcpRes?.data || [],
        commands: cmdRes?.data || [],
      };

      if (process.env.TRIGGER_PROMPT_CMD === "1") {
        try {
          const sess = await ctx.session.create({ title: "v2-24-prompt-check", archived: true });
          await ctx.session.command({
            sessionID: sess.id,
            name: "runbooks:incident-report",
            text: "INC-4242",
          });
          await ctx.session.wait({ sessionID: sess.id });
          snapshot.promptCommand = { ok: true, sessionID: sess.id };
        } catch (err: any) {
          snapshot.promptCommand = { ok: false, error: String(err) };
        }
      }

      fs.mkdirSync(path.dirname(outPath), { recursive: true });
      fs.writeFileSync(outPath, JSON.stringify(snapshot, null, 2), "utf-8");
    });
  },
});
