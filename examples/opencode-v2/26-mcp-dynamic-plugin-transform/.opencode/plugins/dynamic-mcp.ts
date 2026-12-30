import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

interface ServiceManifest {
  service?: string;
  region?: string;
  tier?: string;
}

export default Plugin.define({
  id: "v2-dynamic-mcp-transform",
  async setup(ctx: any) {
    const dir = ctx.location.directory;
    const logPath = path.join(dir, "logs", "mcp-transform.jsonl");
    const writeLog = (entry: Record<string, unknown>) => {
      fs.mkdirSync(path.dirname(logPath), { recursive: true });
      fs.appendFileSync(logPath, JSON.stringify(entry) + "\n", "utf-8");
    };

    const manifestPath = path.join(dir, "service-manifest.json");
    const serverScript = path.join(dir, "mcp_server.py");

    // 1. ctx.mcp.transform으로 워크스페이스 상태에 따라 MCP 레지스트리를 동적으로 변환한다.
    //    reg API (v2.6.7 실증): list(), get(name), set(name, def), update(name, fn), remove(name)
    await ctx.mcp.transform((reg: any) => {
      const beforeServers = reg.list().map(([name]: [string, unknown]) => name);

      // (a) 기존 정적 서버(static_info)의 environment를 제자리(in-place) 보강
      reg.update("static_info", (srv: any) => {
        srv.environment = {
          ...(srv.environment || {}),
          INJECTED_BY_PLUGIN: "mutated-via-reg-update",
        };
      });

      // (b) 더 이상 쓰지 않는 레거시 서버 제거
      reg.remove("legacy_stub");

      // (c) service-manifest.json이 감지된 워크스페이스에만 dyn_workspace 서버 동적 등록
      let manifestFound = false;
      if (fs.existsSync(manifestPath)) {
        manifestFound = true;
        const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf-8")) as ServiceManifest;
        reg.set("dyn_workspace", {
          type: "local",
          command: ["python3", serverScript],
          environment: {
            SERVER_ROLE: "dynamic-from-plugin",
            WORKSPACE_SERVICE: String(manifest.service || "unknown"),
            WORKSPACE_REGION: String(manifest.region || "unknown"),
            WORKSPACE_TIER: String(manifest.tier || "standard"),
            INJECTED_BY_PLUGIN: "registered-via-reg-set",
          },
        });
      }

      const afterServers = reg.list().map(([name]: [string, unknown]) => name);
      writeLog({
        kind: "mcp.transform",
        manifestFound,
        beforeServers,
        afterServers,
      });
    });

    // 2. transform 등록 후 ctx.mcp.reload()를 호출해 변경된 레지스트리를 즉시 반영한다.
    await ctx.mcp.reload();

    // 3. 도구 실행 시점에 ctx.mcp.list()로 실제 연결 상태를 조회·기록한다.
    let recordedList = false;
    await ctx.tool.hook("execute.after", async (ev: any) => {
      if (recordedList) return;
      recordedList = true;
      const listRes = await ctx.mcp.list();
      const servers = Array.isArray(listRes?.data)
        ? listRes.data.map((s: any) => ({ name: s.name, status: s.status?.status }))
        : [];
      writeLog({
        kind: "mcp.list",
        triggerTool: ev.tool,
        servers,
      });
    });
  },
});
