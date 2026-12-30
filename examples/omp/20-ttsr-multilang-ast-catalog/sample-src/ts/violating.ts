// Violating TypeScript sample: triggers both no-ts-any and no-console-log AST rules.

export function ingestPayload(raw: any): string {
  const parsed: any = raw;
  console.log("debug-payload", parsed);
  return String((parsed as any).id);
}
