import { Plugin } from "@opencode/plugin";

const PATTERNS: Array<[RegExp, string]> = [
  [/sk-live-[A-Za-z0-9]{8,}/g, "[REDACTED-API-KEY]"],
  [/Bearer\s+[A-Za-z0-9._-]{12,}/g, "Bearer [REDACTED-TOKEN]"],
];

function redact(text: string): string {
  let out = text;
  for (const [re, rep] of PATTERNS) out = out.replace(re, rep);
  return out;
}

export default Plugin.define({
  id: "v2-output-redactor",
  async setup(ctx) {
    // v2 execute.after에서 모델에게 전달되는 텍스트는 ev.result.content[].text 에 들어 있다.
    await ctx.tool.hook("execute.after", (ev: any) => {
      if (Array.isArray(ev.result?.content)) {
        for (const part of ev.result.content) {
          if (typeof part?.text === "string") {
            part.text = redact(part.text);
          }
        }
      }
      if (typeof ev.result?.output === "string") {
        ev.result.output = redact(ev.result.output);
      } else if (typeof ev.result?.output?.output === "string") {
        ev.result.output.output = redact(ev.result.output.output);
      }
    });
  },
});
