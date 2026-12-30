import fs from "node:fs";
import path from "node:path";

const REDACT_RULES: Array<[RegExp, string]> = [
  [/sk-live-[A-Za-z0-9]{8,}/g, "[REDACTED-API-KEY]"],
  [/Bearer\s+[A-Za-z0-9._-]{12,}/g, "Bearer [REDACTED-JWT]"],
];

function redactDeep(value: unknown): { value: unknown; count: number } {
  if (typeof value === "string") {
    let out = value;
    let count = 0;
    for (const [re, replacement] of REDACT_RULES) {
      out = out.replace(re, () => {
        count += 1;
        return replacement;
      });
    }
    return { value: out, count };
  }
  if (Array.isArray(value)) {
    let total = 0;
    const mapped = value.map((item) => {
      const r = redactDeep(item);
      total += r.count;
      return r.value;
    });
    return { value: mapped, count: total };
  }
  if (value && typeof value === "object") {
    let total = 0;
    const copy: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value)) {
      const r = redactDeep(v);
      total += r.count;
      copy[k] = r.value;
    }
    return { value: copy, count: total };
  }
  return { value, count: 0 };
}

export default function ciAuditGuardExtension(pi: any) {
  const auditPath = process.env.OMP_CI_AUDIT_LOG || path.join(process.cwd(), "logs", "ci-audit.jsonl");

  pi.events.on("ci-audit:record", (entry: Record<string, unknown>) => {
    fs.mkdirSync(path.dirname(auditPath), { recursive: true });
    fs.appendFileSync(auditPath, JSON.stringify({ ts: new Date().toISOString(), ...entry }) + "\n", "utf-8");
  });

  pi.on("before_agent_start", async (ev: any) => ({
    systemPrompt: [...ev.systemPrompt, "[CI-PR-AUDIT-ENV] pipeline=pr-gate"],
  }));

  pi.on("tool_call", async (ev: any) => {
    const targetPath = String(ev.input?.path || "");
    if (ev.toolName === "read" && /(?:^|[\\/])\.env(?!\.example)(?:\.|$)/.test(targetPath)) {
      pi.events.emit("ci-audit:record", {
        phase: "blocked",
        toolName: ev.toolName,
        target: targetPath,
        reason: "dotenv_policy",
      });
      return {
        block: true,
        reason: "[ci-audit-guard] .env 파일 직접 읽기는 금지되어 있습니다. .env.example을 참조하세요.",
      };
    }
  });

  pi.on("tool_result", async (ev: any) => {
    const contentRes = redactDeep(ev.content || []);
    const detailsRes = ev.details !== undefined ? redactDeep(ev.details) : { value: undefined, count: 0 };
    const totalRedacted = contentRes.count + detailsRes.count;

    pi.events.emit("ci-audit:record", {
      phase: "executed",
      toolName: ev.toolName,
      isError: Boolean(ev.isError),
      redactedCount: totalRedacted,
    });

    const patch: Record<string, unknown> = { content: contentRes.value };
    if (ev.details !== undefined) {
      patch.details = detailsRes.value;
    }
    return patch;
  });
}
