import { Plugin } from "@opencode/plugin";

const ONCALL: Record<string, { team: string; engineer: string; slack: string }> = {
  payment: { team: "결제 플랫폼팀", engineer: "@park-pay", slack: "#inc-payment" },
  auth: { team: "인증 보안팀", engineer: "@choi-auth", slack: "#inc-auth" },
};

export default Plugin.define({
  id: "v2-custom-tool",
  async setup(ctx) {
    // ctx.tool.transform은 도구 레지스트리(list, get, add, update, remove)를 넘긴다.
    await ctx.tool.transform((reg: any) => {
      reg.add({
        id: "team_oncall",
        name: "team_oncall",
        options: { codemode: false },
        description: "사내 서비스의 현재 온콜 담당자와 장애 채널을 조회한다.",
        input: {
          type: "object",
          properties: {
            service: { type: "string", description: "서비스 이름 (payment, auth)" },
          },
          required: ["service"],
        },
        output: {
          type: "object",
          properties: {
            found: { type: "boolean" },
            team: { type: "string" },
            engineer: { type: "string" },
            slack: { type: "string" },
          },
          required: ["found"],
        },
        async execute(args: { service: string }) {
          const hit = ONCALL[String(args.service || "").toLowerCase()];
          if (!hit) {
            return {
              output: { found: false },
              content: [{ type: "text", text: `알 수 없는 서비스: ${args.service}` }],
            };
          }
          return {
            output: { found: true, ...hit },
            content: [{ type: "text", text: `${hit.team} · ${hit.engineer} (${hit.slack})` }],
          };
        },
      });
    });
  },
});
