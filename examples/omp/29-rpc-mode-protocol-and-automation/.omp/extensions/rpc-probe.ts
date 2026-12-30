import fs from "node:fs";
import path from "node:path";

// RPC 모드(`--mode rpc` vs `--mode rpc --no-ui`)에서 확장의 `ctx.mode`·`ctx.hasUI`와
// `available_commands_update`의 커스텀 명령 노출을 검증하기 위한 경량 확장입니다.
export default function rpcProbeExtension(pi: any) {
  pi.registerCommand("rpc-status", {
    description: "Report RPC extension headless/UI status",
    async handler() {
      // no-op: available_commands_update 카탈로그 노출 검증용
    },
  });

  pi.on("session_start", async (_event: any, ctx: any) => {
    const outPath = process.env.OMP_RPC_EXT_LOG;
    if (!outPath) return;
    fs.mkdirSync(path.dirname(outPath), { recursive: true });
    fs.appendFileSync(
      outPath,
      JSON.stringify({
        mode: ctx?.mode,
        hasUI: Boolean(ctx?.hasUI),
        sessionId: ctx?.sessionManager?.getSessionId?.() ?? null,
      }) + "\n",
      "utf-8",
    );
  });
}
