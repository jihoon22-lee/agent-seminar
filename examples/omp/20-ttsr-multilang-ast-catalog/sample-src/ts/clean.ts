// Clean TypeScript sample: comments and string literals mention banned patterns,
// but zero real AST violations exist.
// Avoid: console.log("debug", payload);
// Avoid: const bad: any = fetchData(); (bad as any).id

export interface AuditEvent {
  requestId: string;
  userId: string;
}

export const POLICY_GUIDE =
  'Never leave console.log(user) or const x: any = 1 or (resp as any).body in production.';

export function formatEvent(input: unknown): string {
  if (typeof input === "object" && input !== null && "requestId" in input) {
    const record = input as AuditEvent;
    return `${record.requestId}:${record.userId}`;
  }
  return "anonymous";
}
