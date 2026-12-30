import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";
import { compileRules, evaluateCommand } from "./rules.mjs";

interface ExtraRuleOption {
  id: string;
  pattern: string;
  unless?: string;
  flags?: string;
  message?: string;
}

interface DangerGuardOptions {
  mode?: "enforce" | "audit";
  allowForceWithLease?: boolean;
  disabledRules?: string[];
  extraRules?: ExtraRuleOption[];
  logFile?: string;
}

function appendJsonl(filePath: string, record: Record<string, unknown>): void {
  try {
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.appendFileSync(filePath, JSON.stringify({ ts: new Date().toISOString(), ...record }) + "\n", "utf-8");
  } catch {
    // 로그 기록 실패가 보안 차단을 막아서는 안 된다.
  }
}

export default Plugin.define({
  id: "v2-danger-guard",
  async setup(ctx) {
    const opts = ((ctx as any).options || {}) as DangerGuardOptions;
    const mode: "enforce" | "audit" = opts.mode === "audit" ? "audit" : "enforce";
    const rules = compileRules(opts);
    const logRel = typeof opts.logFile === "string" && opts.logFile.trim() ? opts.logFile : "logs/danger-guard.jsonl";
    const logPath = path.resolve(ctx.location.directory, logRel);

    appendJsonl(logPath, {
      event: "loaded",
      pluginId: "v2-danger-guard",
      mode,
      allowForceWithLease: opts.allowForceWithLease !== false,
      ruleCount: rules.length,
      extraRuleIds: Array.isArray(opts.extraRules) ? opts.extraRules.map((r) => r.id) : [],
      disabledRules: Array.isArray(opts.disabledRules) ? opts.disabledRules : [],
    });

    await ctx.tool.hook("execute.before", (event) => {
      if (event.tool !== "shell") return;
      const command = String((event.input as Record<string, unknown> | undefined)?.command ?? "");
      const matched = evaluateCommand(command, rules);
      if (!matched) return;

      const verdict = mode === "enforce" ? "blocked" : "audit-hit";
      appendJsonl(logPath, {
        event: verdict,
        ruleId: matched.id,
        mode,
        command: command.replace(/\s+/g, " ").slice(0, 200),
      });

      if (mode === "enforce") {
        throw new Error(`[danger-guard:${matched.id}] ${matched.message}`);
      }
    });
  },
});
