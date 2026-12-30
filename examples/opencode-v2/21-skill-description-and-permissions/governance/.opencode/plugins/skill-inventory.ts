import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

/**
 * SKILL_INVENTORY_FILE 환경 변수가 지정된 경우, 런타임 ctx.skill.list() 결과를 기록한다.
 * permissions의 deny/ask 규칙과 무관하게 ctx.skill.list()가 어떤 스킬과 속성(autoinvoke 등)을
 * 반환하는지 확인하기 위한 관측용 플러그인이다.
 */
export default Plugin.define({
  id: "v2-21-skill-inventory",
  async setup(ctx: any) {
    const outPath = process.env.SKILL_INVENTORY_FILE;
    if (!outPath) return;

    let written = false;
    await ctx.tool.hook("execute.before", async () => {
      if (written) return;
      written = true;
      const res = await ctx.skill.list();
      const data = Array.isArray(res?.data) ? res.data : [];
      fs.mkdirSync(path.dirname(outPath), { recursive: true });
      fs.writeFileSync(
        outPath,
        JSON.stringify(
          data.map((s: any) => ({
            id: s.id,
            name: s.name,
            hasDescription: Boolean(s.description),
            autoinvoke: s.autoinvoke,
            path: s.path,
          })),
          null,
          2,
        ),
        "utf-8",
      );
    });
  },
});
