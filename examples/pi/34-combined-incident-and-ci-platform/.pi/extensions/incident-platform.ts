import fs from "node:fs";
import path from "node:path";
import { type ExtensionAPI, isToolCallEventType } from "@earendil-works/pi-coding-agent";

const ENV_FILE_RE = /(?:^|[\\/])\.env(?:\.(?!example\b)[\w.-]+)?$/i;
const DANGEROUS_BASH_RE = /\b(rm\s+-rf|kubectl\s+delete|drop\s+table)\b|\bcat\s+.*\.env\b/i;

const REDACT_RULES: Array<[RegExp, string]> = [
  [/sk-live-[A-Za-z0-9]{8,}/g, "[REDACTED-API-KEY]"],
  [/Bearer\s+eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+/g, "Bearer [REDACTED-JWT]"],
  [/eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}/g, "[REDACTED-JWT]"],
];

function scrubString(input: string): { value: string; hits: number } {
  let out = input;
  let hits = 0;
  for (const [re, replacement] of REDACT_RULES) {
    out = out.replace(re, () => {
      hits += 1;
      return replacement;
    });
  }
  return { value: out, hits };
}

function scrubRecursive(node: unknown): { value: unknown; hits: number } {
  if (typeof node === "string") {
    return scrubString(node);
  }
  if (Array.isArray(node)) {
    let total = 0;
    const mapped = node.map((item) => {
      const res = scrubRecursive(item);
      total += res.hits;
      return res.value;
    });
    return { value: mapped, hits: total };
  }
  if (node && typeof node === "object") {
    let total = 0;
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(node as Record<string, unknown>)) {
      const res = scrubRecursive(v);
      total += res.hits;
      out[k] = res.value;
    }
    return { value: out, hits: total };
  }
  return { value: node, hits: 0 };
}

export default function incidentPlatformExtension(pi: ExtensionAPI) {
  // 1. CLI 커스텀 플래그 등록 (--env-tier dev|staging|prod)
  pi.registerFlag("env-tier", {
    description: "Target deployment environment tier for incident response (dev|staging|prod)",
    type: "string",
    default: "staging",
  });

  const getEnvTier = (): string => {
    const val = pi.getFlag("env-tier");
    return typeof val === "string" && val.trim() ? val.trim() : "staging";
  };

  const writeAudit = (cwd: string, record: Record<string, unknown>) => {
    const auditPath = process.env.PI_AUDIT_LOG_PATH || path.join(cwd, "logs", "incident-audit.jsonl");
    fs.mkdirSync(path.dirname(auditPath), { recursive: true });
    fs.appendFileSync(
      auditPath,
      JSON.stringify({ ts: new Date().toISOString(), envTier: getEnvTier(), ...record }) + "\n",
      "utf-8",
    );
  };

  // 2. before_agent_start: 서비스 컨텍스트 + env-tier 플래그 값을 시스템 프롬프트에 동적 주입
  pi.on("before_agent_start", async (event) => {
    const tier = getEnvTier();
    const policy =
      tier === "prod"
        ? "strict-readonly-triage (no destructive ops, mandatory secret redaction)"
        : "standard-triage";
    return {
      systemPrompt:
        `${event.systemPrompt}\n\n` +
        `[INCIDENT-PLATFORM] env_tier=${tier} policy="${policy}" services=payment-gateway,checkout-api`,
    };
  });

  // 3. tool_call: .env 읽기 및 위험한 bash 명령 차단 + 감사 로그 기록
  pi.on("tool_call", async (event, ctx) => {
    if (isToolCallEventType("read", event)) {
      if (ENV_FILE_RE.test(event.input.path)) {
        writeAudit(ctx.cwd, {
          phase: "blocked",
          toolName: "read",
          target: event.input.path,
          reason: "dotenv_protected",
        });
        return {
          block: true,
          reason: "[incident-guard] .env 파일 읽기가 차단되었습니다. .env.example을 참조하세요.",
        };
      }
    }
    if (isToolCallEventType("bash", event)) {
      if (DANGEROUS_BASH_RE.test(event.input.command)) {
        writeAudit(ctx.cwd, {
          phase: "blocked",
          toolName: "bash",
          target: event.input.command,
          reason: "dangerous_command",
        });
        return {
          block: true,
          reason: `[incident-guard] 위험한 bash 명령 차단: ${event.input.command}`,
        };
      }
    }
  });

  // 4. tool_result: 재귀 API 키/JWT 마스킹 + JSONL 감사 로그 기록
  pi.on("tool_result", async (event, ctx) => {
    const scrubbedContent = scrubRecursive(event.content ?? []);
    const scrubbedDetails = scrubRecursive(event.details);
    const hasStructured = event.structuredContent !== undefined;
    const scrubbedStructured = hasStructured ? scrubRecursive(event.structuredContent) : { value: undefined, hits: 0 };
    const totalRedacted = scrubbedContent.hits + scrubbedDetails.hits + scrubbedStructured.hits;

    writeAudit(ctx.cwd, {
      phase: "executed",
      toolName: event.toolName,
      parentToolCallId: event.parentToolCallId ?? null,
      isError: Boolean(event.isError),
      redactedCount: totalRedacted,
    });

    if (totalRedacted === 0) return;

    const patch: Record<string, unknown> = {
      content: scrubbedContent.value,
      details: scrubbedDetails.value,
    };
    if (hasStructured) {
      patch.structuredContent = scrubbedStructured.value;
    }
    return patch;
  });
}
