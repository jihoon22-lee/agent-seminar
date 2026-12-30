import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

export default Plugin.define({
  id: "v2-dynamic-resources",
  async setup(ctx) {
    const tracePath = path.join(ctx.location.directory, "logs", "transform.jsonl");
    const log = (entry: Record<string, unknown>) => {
      fs.mkdirSync(path.dirname(tracePath), { recursive: true });
      fs.appendFileSync(tracePath, JSON.stringify(entry) + "\n", "utf-8");
    };

    // 1. reg.update(id, mutator)는 인자 객체를 제자리(in-place)에서 수정한다.
    //    reg.remove(id)로 불필요한 내장 도구(websearch 등)를 동적으로 제거할 수도 있다.
    await ctx.tool.transform((reg: any) => {
      reg.update("read", (tool: any) => {
        tool.description = `${tool.description} [TEAM-HINT: 민감 설정 파일 대신 *.example을 우선 확인하세요.]`;
      });
      reg.remove("websearch");
      log({ kind: "tool.transformed", updated: "read", removed: "websearch" });
    });

    // 2. ctx.agent.list()는 { location, data: [...] } 구조를 반환한다.
    const agentsRes: any = await ctx.agent.list();
    const agentList = Array.isArray(agentsRes?.data) ? agentsRes.data : [];
    log({
      kind: "inventory",
      appVersion: ctx.app?.version,
      agentIds: agentList.map((a: any) => a?.id),
    });
  },
});
