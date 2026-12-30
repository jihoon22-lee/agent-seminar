import { Plugin } from "@opencode/plugin";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const PROTECTED_BRANCHES = new Set(["main", "master"]);
const FORBIDDEN_MARKERS: Array<{ id: string; re: RegExp }> = [
  { id: "todo-no-merge", re: /TODO\s*\(\s*NO-MERGE\s*\)/i },
  { id: "debug-secret", re: /DEBUG_SECRET/ },
  { id: "hardcoded-live-key", re: /sk-live-[A-Za-z0-9]{8,}/ },
];

function currentBranch(dir: string): string {
  try {
    return execFileSync("git", ["rev-parse", "--abbrev-ref", "HEAD"], {
      cwd: dir,
      encoding: "utf-8",
      stdio: ["ignore", "pipe", "ignore"],
    }).trim();
  } catch {
    return "unknown";
  }
}

function isLinkedWorktree(dir: string): boolean {
  try {
    const gitPath = path.join(dir, ".git");
    return fs.existsSync(gitPath) && fs.statSync(gitPath).isFile();
  } catch {
    return false;
  }
}

function findMarkerViolations(text: string): string[] {
  const hits: string[] = [];
  for (const m of FORBIDDEN_MARKERS) {
    if (m.re.test(text)) hits.push(m.id);
  }
  return hits;
}

export default Plugin.define({
  id: "v2-pr-gate",
  async setup(ctx) {
    const dir = ctx.location.directory;
    const logDir = path.join(dir, "logs");
    fs.mkdirSync(logDir, { recursive: true });
    const logPath = path.join(logDir, "pr-gate.jsonl");

    const record = (entry: Record<string, unknown>) => {
      fs.appendFileSync(logPath, JSON.stringify({ ts: new Date().toISOString(), ...entry }) + "\n", "utf-8");
    };

    const bootBranch = currentBranch(dir);
    const bootWorktree = isLinkedWorktree(dir);
    record({ kind: "loaded", dir, branch: bootBranch, isWorktree: bootWorktree });

    // 1. 실행 전 게이트: 보호 브랜치(main/master) 직접 수정 차단 + 금지 품질 마커 차단
    await ctx.tool.hook("execute.before", (ev) => {
      if (ev.tool !== "write" && ev.tool !== "edit") return;
      const branch = currentBranch(dir);
      const inp = (ev.input || {}) as Record<string, unknown>;
      const target = String(inp.path ?? inp.filePath ?? "");

      if (PROTECTED_BRANCHES.has(branch)) {
        record({ kind: "blocked", rule: "protected-branch", branch, tool: ev.tool, target });
        throw new Error(
          `[pr-gate:protected-branch] 보호 브랜치(${branch})에서는 파일을 직접 수정할 수 없습니다. ` +
            `'opencode run --worktree <이름>' 또는 별도 feature 브랜치에서 작업하세요.`,
        );
      }

      const body = String(inp.content ?? inp.newString ?? inp.new_string ?? "");
      const violations = findMarkerViolations(body);
      if (violations.length > 0) {
        record({ kind: "blocked", rule: "quality-marker", branch, tool: ev.tool, target, violations });
        throw new Error(
          `[pr-gate:quality-marker] 머지 금지 마커(${violations.join(", ")})가 포함되어 쓰기가 차단되었습니다. ` +
            `임시 디버그 코드와 TODO(NO-MERGE)를 제거한 뒤 다시 시도하세요.`,
        );
      }
    });

    // 2. 커스텀 품질 게이트 도구(pr_diff_gate): ctx.vcs.status() + ctx.vcs.diff({ mode: "working" }) 검사
    // shell 이 차단된 pr-reviewer 에이전트도 이 도구로 안전하게 VCS Diff 상태를 검증할 수 있다.
    await ctx.tool.transform((reg: any) => {
      reg.add({
        id: "pr_diff_gate",
        name: "pr_diff_gate",
        options: { codemode: false },
        description: "현재 작업 트리의 Git 브랜치·worktree 격리 여부·VCS diff 위생(금지 마커 검사)을 검증한다.",
        input: {
          type: "object",
          properties: {},
        },
        output: {
          type: "object",
          properties: {
            branch: { type: "string" },
            isProtectedBranch: { type: "boolean" },
            isWorktree: { type: "boolean" },
            worktreeCount: { type: "number" },
            changedFiles: { type: "array", items: { type: "string" } },
            totalAdditions: { type: "number" },
            totalDeletions: { type: "number" },
            cleanDiff: { type: "boolean" },
            violations: { type: "array", items: { type: "string" } },
            gateVerdict: { type: "string" },
          },
          required: ["branch", "isProtectedBranch", "isWorktree", "cleanDiff", "gateVerdict"],
        },
        async execute() {
          const branch = currentBranch(dir);
          const isProtected = PROTECTED_BRANCHES.has(branch);
          const wt = isLinkedWorktree(dir);

          const statusRes = (await ctx.vcs.status()) as { data?: Array<{ file: string; additions?: number; deletions?: number }> };
          const diffRes = (await ctx.vcs.diff({ mode: "working" })) as { data?: Array<{ file: string; patch?: string }> };

          let worktreeCount = 1;
          try {
            const wtList = (await (ctx.worktree as any).list({ projectID: ctx.location.project.id })) as unknown[];
            if (Array.isArray(wtList)) worktreeCount = wtList.length;
          } catch {
            // worktree 목록 조회 실패 시 기본값 유지
          }

          const statusItems = (statusRes?.data || []).filter((item) => !item.file.startsWith("logs/"));
          const diffItems = (diffRes?.data || []).filter((item) => !item.file.startsWith("logs/"));

          const violations: string[] = [];
          if (isProtected && statusItems.length > 0) {
            violations.push(`dirty-on-protected-branch:${branch}`);
          }
          for (const d of diffItems) {
            for (const v of findMarkerViolations(String(d.patch || ""))) {
              violations.push(`${d.file}:${v}`);
            }
          }

          const totalAdditions = statusItems.reduce((acc, it) => acc + Number(it.additions || 0), 0);
          const totalDeletions = statusItems.reduce((acc, it) => acc + Number(it.deletions || 0), 0);
          const result = {
            branch,
            isProtectedBranch: isProtected,
            isWorktree: wt,
            worktreeCount,
            changedFiles: statusItems.map((it) => it.file),
            totalAdditions,
            totalDeletions,
            cleanDiff: statusItems.length === 0,
            violations,
            gateVerdict: violations.length === 0 ? "PASS" : "FAIL",
          };

          record({ kind: "pr_diff_gate", ...result });
          return {
            output: result,
            content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
          };
        },
      });
    });
  },
});
