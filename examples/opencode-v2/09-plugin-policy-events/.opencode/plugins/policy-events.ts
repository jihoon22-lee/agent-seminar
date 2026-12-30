import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

export default Plugin.define({
  id: "v2-policy-and-events",
  async setup(ctx) {
    const logDir = path.join(ctx.location.directory, "logs");
    fs.mkdirSync(logDir, { recursive: true });
    const tracePath = path.join(logDir, "policy-events.jsonl");

    // 1. 권한 평가 훅: v2는 셸 파이프라인을 개별 명령 배열(event.resources)로 파싱해 넘긴다.
    // 정적 설정이 allow라도 위험 명령(git push --force 등)이 감지되면 동적으로 deny로 격상한다.
    await ctx.permission.hook("evaluate", (event) => {
      const list = Array.isArray(event.resources) ? event.resources.map(String) : [];
      const dangerous = event.action === "shell" && list.some((r) => /git\s+push\b.*--force/i.test(r));
      if (dangerous) {
        event.effect = "deny";
      }
      fs.appendFileSync(
        tracePath,
        JSON.stringify({
          kind: "permission.evaluate",
          action: event.action,
          resources: list,
          effect: event.effect,
          overridden: dangerous,
        }) + "\n",
        "utf-8"
      );
    });

    // 2. 서버 이벤트 스트림 구독
    await ctx.event.subscribe((ev: any) => {
      const etype = ev?.type || ev?.name || "unknown";
      fs.appendFileSync(tracePath, JSON.stringify({ kind: "event", type: etype }) + "\n", "utf-8");
    });
  },
});
