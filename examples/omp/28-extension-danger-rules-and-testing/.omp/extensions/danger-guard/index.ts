import fs from "node:fs";
import path from "node:path";
import { evaluateCommand } from "./rules.mjs";

type GuardMode = "enforce" | "audit";

function normalizeMode(raw: unknown): GuardMode {
  return String(raw || "").trim().toLowerCase() === "audit" ? "audit" : "enforce";
}

function appendAudit(record: Record<string, unknown>): void {
  const auditPath = process.env.OMP_GUARD_AUDIT;
  if (!auditPath) return;
  fs.mkdirSync(path.dirname(auditPath), { recursive: true });
  fs.appendFileSync(auditPath, JSON.stringify({ ts: new Date().toISOString(), ...record }) + "\n", "utf-8");
}

// 디렉터리 확장 진입점(`.omp/extensions/danger-guard/index.ts`):
// `rules.mjs`를 같은 폴더에 두어도 OMP는 `index.ts`만 확장으로 로드합니다.
export default function dangerGuardExtension(pi: any) {
  let mode: GuardMode = "enforce";

  // CLI 플래그 등록: `--guard-mode enforce|audit`
  pi.registerFlag("guard-mode", {
    type: "string",
    default: "enforce",
    description: "Danger guard mode: enforce (block) or audit (log only)",
  });

  // 주의: pi.getFlag()는 확장 팩토리 본문이 아니라 session_start 이후 핸들러에서 읽어야 합니다.
  pi.on("session_start", async () => {
    mode = normalizeMode(pi.getFlag("guard-mode"));
    appendAudit({
      event: "guard_loaded",
      mode,
      source: process.env.OMP_GUARD_SOURCE || "danger-guard",
    });
  });

  pi.on("tool_call", async (event: any) => {
    if (event.toolName !== "bash") return;
    const command = String(event.input?.command || "");
    const activeMode = normalizeMode(pi.getFlag("guard-mode") || mode);
    const verdict = evaluateCommand(command);

    if (!verdict.blocked) {
      return;
    }

    if (activeMode === "audit") {
      appendAudit({
        event: "audit_hit",
        mode: activeMode,
        ruleId: verdict.ruleId,
        category: verdict.category,
        command,
      });
      return;
    }

    appendAudit({
      event: "blocked",
      mode: activeMode,
      ruleId: verdict.ruleId,
      category: verdict.category,
      command,
    });
    return {
      block: true,
      reason: `[danger-guard:${verdict.ruleId}] ${verdict.message}`,
    };
  });
}
