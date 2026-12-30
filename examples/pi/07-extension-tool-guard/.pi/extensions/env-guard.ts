import { type ExtensionAPI, isToolCallEventType } from "@earendil-works/pi-coding-agent";
import fs from "node:fs";
import path from "node:path";

const ENV_RE = /(?:^|[\\/])\.env(?:\.(?!example\b)[\w.-]+)?$/i;

export default function envGuardExtension(pi: ExtensionAPI) {
  const auditPath = path.join(process.cwd(), "logs", "pi-audit.jsonl");

  const log = (entry: Record<string, unknown>) => {
    fs.mkdirSync(path.dirname(auditPath), { recursive: true });
    fs.appendFileSync(auditPath, JSON.stringify(entry) + "\n", "utf-8");
  };

  pi.on("tool_call", async (event) => {
    if (isToolCallEventType("read", event)) {
      if (ENV_RE.test(event.input.path)) {
        log({ phase: "blocked", toolName: "read", target: event.input.path });
        return { block: true, reason: "[pi-guard] .env 파일 읽기는 차단되었습니다. .env.example을 읽으세요." };
      }
    }
    if (isToolCallEventType("bash", event)) {
      if (/\brm\s+-rf\b/.test(event.input.command) || /\bcat\s+.*\.env\b/.test(event.input.command)) {
        log({ phase: "blocked", toolName: "bash", target: event.input.command });
        return { block: true, reason: `[pi-guard] 위험한 bash 명령 차단: ${event.input.command}` };
      }
    }
  });

  pi.on("tool_result", async (event) => {
    log({ phase: "executed", toolName: event.toolName, isError: event.isError });
  });
}
