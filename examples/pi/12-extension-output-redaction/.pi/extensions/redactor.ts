import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const REDACT_RULES: Array<[RegExp, string]> = [
  [/sk-live-[A-Za-z0-9]{8,}/g, "[PI-REDACTED-KEY]"],
  [/Bearer\s+[A-Za-z0-9._-]{12,}/g, "Bearer [PI-REDACTED-JWT]"],
];

function scrub(text: string): string {
  let out = text;
  for (const [re, rep] of REDACT_RULES) out = out.replace(re, rep);
  return out;
}

export default function outputRedactor(pi: ExtensionAPI) {
  pi.on("tool_result", async (event) => {
    const content = (event.content || []).map((block: any) =>
      block?.type === "text" && typeof block.text === "string"
        ? { ...block, text: scrub(block.text) }
        : block
    );
    return { content };
  });
}
