const RULES: Array<[RegExp, string]> = [
  [/sk-live-[A-Za-z0-9]{8,}/g, "[OMP-REDACTED-KEY]"],
  [/Bearer\s+[A-Za-z0-9._-]{12,}/g, "Bearer [OMP-REDACTED-JWT]"],
];

function scrub(text: string): string {
  let out = text;
  for (const [re, rep] of RULES) out = out.replace(re, rep);
  return out;
}

// 주의: OMP ExtensionAPI 메서드는 구조분해 금지 — 반드시 pi.on(...)으로 호출
export default function contextAndRedaction(pi: any) {
  pi.on("before_agent_start", async (ev: any) => ({
    systemPrompt: `${ev.systemPrompt || ""}\n\n[OMP-RUNTIME-CTX] cluster=${process.env.OMP_DEMO_CLUSTER || "dev"}`,
  }));

  pi.on("tool_result", async (ev: any) => ({
    content: (ev.content || []).map((c: any) =>
      c?.type === "text" && typeof c.text === "string" ? { ...c, text: scrub(c.text) } : c
    ),
  }));
}
