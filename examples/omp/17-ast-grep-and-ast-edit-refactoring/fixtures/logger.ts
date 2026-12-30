// console.log("line-comment-decoy") -- 한 줄 주석은 무시되어야 함
/* console.log("block-comment-decoy") -- 블록 주석도 무시되어야 함 */

export const auditLogger = {
  info: (...args: unknown[]) => args,
};

export function emitAudit(actor: string, action: string): string {
  const example = "console.log('string-literal-decoy')";
  console.log("audit-start", actor);
  console.log(actor, action, Date.now());
  return example;
}
