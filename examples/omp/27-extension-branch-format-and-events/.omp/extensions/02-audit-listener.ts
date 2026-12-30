import fs from "node:fs";
import path from "node:path";

// 두 번째 확장 파일: 정책 로직을 전혀 모른 채 `pi.events` 버스만 구독해 JSONL 감사 로그를 기록합니다.
export default function auditListenerExtension(pi: any) {
  let seq = 0;

  pi.events.on("guard:event", (payload: Record<string, unknown>) => {
    const auditPath = process.env.OMP_AUDIT_LOG;
    if (!auditPath) return;

    seq += 1;
    const record = {
      seq,
      ts: new Date().toISOString(),
      source: "02-audit-listener",
      ...payload,
    };
    fs.mkdirSync(path.dirname(auditPath), { recursive: true });
    fs.appendFileSync(auditPath, JSON.stringify(record) + "\n", "utf-8");
  });
}
