import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

const ENV_FILE_RE = /(?:^|[\\/])\.env(?:\.(?!example\b|sample\b|template\b)[\w.-]+)?$/i;
const SHELL_ENV_RE =
  /(?:cat|head|tail|less|more|grep|awk|sed|bat|python3?|node)\b[^\n]*\.env(?:\.(?!example\b|sample\b|template\b)[\w.-]+)?(?:\s|$|["';|&])/i;

const SECRET_PATTERNS: Array<[RegExp, string]> = [
  [/sk-live-[A-Za-z0-9]{8,}/g, "[REDACTED-API-KEY]"],
  [/Bearer\s+[A-Za-z0-9._-]{12,}/g, "Bearer [REDACTED-TOKEN]"],
];

function redactSecrets(text: string): { text: string; count: number } {
  let out = text;
  let count = 0;
  for (const [re, rep] of SECRET_PATTERNS) {
    const matches = out.match(re);
    if (matches) {
      count += matches.length;
      out = out.replace(re, rep);
    }
  }
  return { text: out, count };
}

export default Plugin.define({
  id: "v2-team-safety-pack",
  async setup(ctx) {
    // v1의 { directory } -> v2의 ctx.location.directory
    const logDir = path.join(ctx.location.directory, "logs");
    fs.mkdirSync(logDir, { recursive: true });
    const logPath = path.join(logDir, "v2-ported.jsonl");

    const record = (entry: Record<string, unknown>) => {
      fs.appendFileSync(logPath, JSON.stringify({ ts: new Date().toISOString(), ...entry }) + "\n", "utf-8");
    };

    record({ kind: "loaded", pluginId: "v2-team-safety-pack", appVersion: ctx.app.version });

    // 책임 1: .env 접근 차단 (v1: "tool.execute.before" + bash + filePath -> v2: shell + path)
    await ctx.tool.hook("execute.before", (ev) => {
      const inp = (ev.input || {}) as Record<string, unknown>;
      if (ev.tool === "read" || ev.tool === "edit" || ev.tool === "write") {
        // v2 기본 인자 키는 path (하위 호환을 위해 filePath 도 함께 확인)
        const target = String(inp.path ?? inp.filePath ?? "");
        if (ENV_FILE_RE.test(target)) {
          record({ kind: "blocked", tool: ev.tool, target: path.basename(target) });
          throw new Error(
            `[v2-ported] 비밀 파일(${path.basename(target)}) 접근이 차단되었습니다. .env.example 파일을 참고하세요.`,
          );
        }
      }
      if (ev.tool === "shell") {
        const cmd = String(inp.command ?? "");
        if (SHELL_ENV_RE.test(cmd)) {
          record({ kind: "blocked", tool: "shell", command: cmd });
          throw new Error(`[v2-ported] shell 명령으로 .env 를 읽을 수 없습니다 (${cmd}). .env.example 을 사용하세요.`);
        }
      }
    });

    // 책임 2 & 5: 도구 출력 시크릿 마스킹 + JSONL 감사 로그
    // (v1: output.output -> v2: ev.result.content[].text 및 ev.result.output)
    await ctx.tool.hook("execute.after", (ev: any) => {
      let redactedCount = 0;
      if (Array.isArray(ev.result?.content)) {
        for (const part of ev.result.content) {
          if (typeof part?.text === "string") {
            const r = redactSecrets(part.text);
            part.text = r.text;
            redactedCount += r.count;
          }
        }
      }
      if (typeof ev.result?.output === "string") {
        const r = redactSecrets(ev.result.output);
        ev.result.output = r.text;
        redactedCount += r.count;
      } else if (typeof ev.result?.output?.output === "string") {
        const r = redactSecrets(ev.result.output.output);
        ev.result.output.output = r.text;
        redactedCount += r.count;
      }

      record({
        kind: "tool.after",
        tool: ev.tool,
        status: ev.status,
        codemode: Boolean(ev.codemode),
        redactedCount,
      });
    });

    // 책임 3: 동적 권한 격상 (v1: permission.ask/permission.asked -> v2: ctx.permission.hook("evaluate"))
    // v2는 복합 셸 명령을 개별 명령 문자열 배열(ev.resources)로 분해해 넘겨준다.
    await ctx.permission.hook("evaluate", (ev) => {
      const resources = Array.isArray(ev.resources) ? ev.resources.map(String) : [];
      const isForcePush = ev.action === "shell" && resources.some((r) => /\bgit\s+push\b.*--force\b/i.test(r));
      if (isForcePush) {
        ev.effect = "deny";
      }
      record({
        kind: "permission.evaluate",
        action: ev.action,
        resources,
        effect: ev.effect,
        escalated: isForcePush,
      });
    });

    // 책임 4: 셸 환경 변수 주입 (v1: "shell.env" -> v2.6.7 실동작 훅: ctx.shell.hook("create.before"))
    // 비교 검증을 위해 "env" 훅도 함께 등록해 v2.6.7 에서 실제로 어느 쪽이 발화하는지 기록한다.
    await (ctx.shell as any).hook("env", (ev: any) => {
      ev.env = { ...(ev.env || {}), V2_SHELL_ENV_HOOK: "fired" };
      record({ kind: "shell.env" });
    });

    await ctx.shell.hook("create.before", (ev) => {
      ev.env = {
        ...(ev.env || {}),
        TEAM_TRACE_ID: "v2-ported-trace",
        PORTING_RUNTIME: "opencode-v2",
      };
      record({ kind: "shell.create.before", command: String(ev.command || "").slice(0, 120) });
    });
  },
});
