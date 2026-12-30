// Note: never use eval(input) in production handlers!
export const POLICY_HINT = "Avoid calling eval(expr) directly.";

export function safeParsePayload(raw: string): Record<string, unknown> {
  return JSON.parse(raw) as Record<string, unknown>;
}
