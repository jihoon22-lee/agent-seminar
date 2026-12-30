// [v1 레거시 참조용] OpenCode v1 (1.19.x) 스타일의 5-in-1 팀 보안 플러그인.
//
// 이 파일은 의도적으로 .opencode/plugins/ 바깥에 두었습니다.
// check.py 가 별도 임시 프로젝트의 .opencode/plugins/ 에 복사해 실행하면,
// opencode v2.6.7 이 v1 named export 함수를 어떻게 처리하는지(조용히 실패 + fail-open) 직접 증명합니다.
//
// v1 -> v2 핵심 변경 매핑:
//   1) export const TeamSafetyPack = async ({ directory }) => ({ ... })
//        -> export default Plugin.define({ id: "...", async setup(ctx) { ... } })
//   2) "tool.execute.before": input.tool === "bash", output.args.filePath
//        -> ctx.tool.hook("execute.before"): ev.tool === "shell", ev.input.path
//   3) "tool.execute.after": output.output = redact(output.output)
//        -> ctx.tool.hook("execute.after"): ev.result.content[].text = redact(...)
//   4) "permission.asked" / "permission.ask": input.permission === "bash"
//        -> ctx.permission.hook("evaluate"): ev.action === "shell", ev.resources[], ev.effect = "deny"
//   5) "shell.env": output.env.TEAM_TRACE_ID = "..."
//        -> ctx.shell.hook("create.before"): ev.env = { ...ev.env, TEAM_TRACE_ID: "..." }
//           (주의: v2.6.7에서 ctx.shell.hook("env")는 등록은 되지만 실제로 발화하지 않음!)

import { appendFileSync, mkdirSync } from "node:fs";
import { basename, join } from "node:path";

const ENV_RE = /(?:^|[\\/])\.env(?:\.(?!example\b|sample\b|template\b)[\w.-]+)?$/i;

export const TeamSafetyPack = async ({ directory }) => {
  const logDir = join(directory, "logs");
  mkdirSync(logDir, { recursive: true });
  appendFileSync(join(logDir, "v1-loaded.log"), "V1_LOADED\n", "utf8");

  return {
    // 1. 도구 실행 전 .env 접근 차단 (v1: bash + filePath)
    "tool.execute.before": async (input, output) => {
      if (input.tool === "read" || input.tool === "edit" || input.tool === "write") {
        const fp = String(output.args?.filePath || "");
        if (ENV_RE.test(fp)) {
          throw new Error(`[v1-safety] .env 접근 차단: ${basename(fp)}`);
        }
      }
      if (input.tool === "bash") {
        const cmd = String(output.args?.command || "");
        if (/\.env(?:\s|$)/.test(cmd)) {
          throw new Error(`[v1-safety] bash 로 .env 접근 차단: ${cmd}`);
        }
      }
    },

    // 2. 도구 실행 후 출력 시크릿 마스킹 (v1: output.output 문자열 직접 치환)
    "tool.execute.after": async (_input, output) => {
      if (typeof output.output === "string") {
        output.output = output.output
          .replace(/sk-live-[A-Za-z0-9]{8,}/g, "[REDACTED-API-KEY]")
          .replace(/Bearer\s+[A-Za-z0-9._-]{12,}/g, "Bearer [REDACTED-TOKEN]");
      }
    },

    // 3. 권한 질의 이벤트 가로채기 (v1: permission.ask / permission.asked)
    "permission.ask": async (input, output) => {
      if (input.permission === "bash" && /git\s+push\b.*--force/i.test(String(input.patterns || ""))) {
        output.status = "deny";
      }
    },

    // 4. 셸 환경 변수 주입 (v1: shell.env)
    "shell.env": async (_input, output) => {
      output.env.TEAM_TRACE_ID = "v1-legacy-trace";
    },
  };
};
