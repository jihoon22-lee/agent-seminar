import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

const ENV_FILE_RE = /(?:^|[\\/])\.env(?:\.(?!example\b|sample\b|template\b)[\w.-]+)?$/i;
const SECRET_PATTERNS: Array<[RegExp, string]> = [
  [/sk-live-[A-Za-z0-9]{8,}/g, "[REDACTED-API-KEY]"],
  [/Bearer\s+[A-Za-z0-9._-]{12,}/g, "Bearer [REDACTED-TOKEN]"],
  [/postgres:\/\/([^:\s]+):([^@\s]+)@/g, "postgres://$1:[REDACTED-DB-PASS]@"],
];

function redactString(text: string): { text: string; hits: number } {
  let out = text;
  let hits = 0;
  for (const [re, rep] of SECRET_PATTERNS) {
    const m = out.match(re);
    if (m) {
      hits += m.length;
      out = out.replace(re, rep);
    }
  }
  return { text: out, hits };
}

function redactDeep(value: unknown): { value: unknown; hits: number } {
  if (typeof value === "string") {
    const r = redactString(value);
    return { value: r.text, hits: r.hits };
  }
  if (Array.isArray(value)) {
    let hits = 0;
    const out = value.map((item) => {
      const r = redactDeep(item);
      hits += r.hits;
      return r.value;
    });
    return { value: out, hits };
  }
  if (value && typeof value === "object") {
    let hits = 0;
    const rec = value as Record<string, unknown>;
    for (const k of Object.keys(rec)) {
      const r = redactDeep(rec[k]);
      rec[k] = r.value;
      hits += r.hits;
    }
    return { value: rec, hits };
  }
  return { value, hits: 0 };
}

export default Plugin.define({
  id: "v2-incident-security",
  async setup(ctx) {
    const root = path.resolve(ctx.location.directory);
    const reportsDir = path.join(root, "reports");
    const logDir = path.join(root, "logs");
    fs.mkdirSync(logDir, { recursive: true });
    const auditPath = path.join(logDir, "incident-audit.jsonl");

    const log = (entry: Record<string, unknown>) => {
      fs.appendFileSync(auditPath, JSON.stringify({ ts: new Date().toISOString(), ...entry }) + "\n", "utf-8");
    };

    log({ kind: "loaded", pluginId: "v2-incident-security" });

    // 1. 실행 전 가드: .env 차단 + reports/ 바깥 쓰기 및 상위 경로 탈출(..) 차단
    await ctx.tool.hook("execute.before", (ev) => {
      const inp = (ev.input || {}) as Record<string, unknown>;
      if (ev.tool === "read" || ev.tool === "edit" || ev.tool === "write") {
        const rawTarget = String(inp.path ?? inp.filePath ?? "");
        if (ENV_FILE_RE.test(rawTarget)) {
          log({ kind: "blocked", rule: "env-guard", tool: ev.tool, target: path.basename(rawTarget) });
          throw new Error(
            `[incident-security:env-guard] 비밀 파일(${path.basename(rawTarget)}) 접근은 차단됩니다. .env.example 을 참고하세요.`,
          );
        }
        if (ev.tool === "write" || ev.tool === "edit") {
          const resolved = path.resolve(root, rawTarget);
          const rel = path.relative(reportsDir, resolved);
          const insideReports = rel !== "" && !rel.startsWith("..") && !path.isAbsolute(rel);
          if (!insideReports) {
            log({ kind: "blocked", rule: "reports-scope", tool: ev.tool, target: rawTarget });
            throw new Error(
              `[incident-security:reports-scope] 포스트모템 보고서는 reports/ 폴더 안에만 저장할 수 있습니다: ${rawTarget}`,
            );
          }
        }
      }
    });

    // 2. 실행 후 시크릿 마스킹(Code Mode MCP 반환값 포함) + JSONL 감사 로그
    await ctx.tool.hook("execute.after", (ev: any) => {
      let redactedHits = 0;
      if (Array.isArray(ev.result?.content)) {
        for (const part of ev.result.content) {
          if (typeof part?.text === "string") {
            const r = redactString(part.text);
            part.text = r.text;
            redactedHits += r.hits;
          }
        }
      }
      if (ev.result && "output" in ev.result && ev.result.output !== undefined) {
        const r = redactDeep(ev.result.output);
        ev.result.output = r.value;
        redactedHits += r.hits;
      }

      log({
        kind: "tool.after",
        tool: ev.tool,
        agent: ev.agent,
        codemode: Boolean(ev.codemode),
        status: ev.status,
        redactedHits,
      });
    });
  },
});
