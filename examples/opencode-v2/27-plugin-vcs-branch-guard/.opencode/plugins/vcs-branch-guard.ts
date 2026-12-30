import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

const DEFAULT_PROTECTED = ["main", "master"];

function getProtectedBranches(): Set<string> {
  const raw = process.env.VCS_GUARD_PROTECTED;
  const list = raw ? raw.split(",").map((s) => s.trim()).filter(Boolean) : DEFAULT_PROTECTED;
  return new Set(list);
}

function shellTargetsProtectedPush(cmd: string, protectedSet: Set<string>): string | null {
  if (!/\bgit\b/.test(cmd) || !/\bpush\b/.test(cmd)) return null;
  if (/(?:^|\s)(?:--dry-run|-n)(?:\s|$)/.test(cmd)) return null;
  for (const branch of protectedSet) {
    // 예: git push origin HEAD:main, git push origin :main, git push origin main
    const refspecRe = new RegExp(`(?:[:\\s/])${branch.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?:\\s|$|["';|&])`);
    if (refspecRe.test(cmd)) return branch;
  }
  return null;
}

function isGitPushOrCommit(cmd: string): "push" | "commit" | null {
  if (!/\bgit\b/.test(cmd)) return null;
  if (/(?:^|\s)(?:--dry-run|-n|--help|-h)(?:\s|$)/.test(cmd)) return null;
  // git switch/checkout -c 로 먼저 새 브랜치로 전환한 뒤 커밋하는 단일 줄은 허용
  if (/\bgit\s+(?:switch\s+-[cC]|checkout\s+-[bB])\s+\S+/.test(cmd)) return null;
  if (/\bgit\s+(?:-\S+\s+\S+\s+)*push\b/.test(cmd)) return "push";
  if (/\bgit\s+(?:-\S+\s+\S+\s+)*commit\b/.test(cmd)) return "commit";
  return null;
}

export default Plugin.define({
  id: "v2-vcs-branch-guard",
  async setup(ctx: any) {
    const dir = ctx.location.directory;
    const logPath = path.join(dir, "logs", "vcs-guard.jsonl");
    const log = (entry: Record<string, unknown>) => {
      fs.mkdirSync(path.dirname(logPath), { recursive: true });
      fs.appendFileSync(logPath, JSON.stringify(entry) + "\n", "utf-8");
    };

    const protectedBranches = getProtectedBranches();

    await ctx.tool.hook("execute.before", async (ev: any) => {
      const tool = String(ev.tool || "");
      const input = (ev.input || {}) as Record<string, any>;

      // 1. ctx.vcs 네이티브 API로 현재 저장소·브랜치·상태·diff 정보를 조회한다.
      let provider: string | null = null;
      let currentBranch: string | null = null;
      let defaultBranch: string | null = null;
      let branchList: string[] = [];
      let statusCount = 0;
      let diffWorkingCount = 0;

      try {
        const info = await ctx.vcs.get();
        provider = info?.data?.provider ?? null;
        currentBranch = info?.data?.branch?.current ?? null;
        defaultBranch = info?.data?.branch?.default ?? null;
      } catch {
        // git 저장소가 아니거나 VCS 미초기화 시 fail-open
      }

      if (provider) {
        try {
          const bl = await ctx.vcs.branch.list();
          branchList = Array.isArray(bl?.data) ? bl.data : [];
        } catch {
          // ignore
        }
        try {
          const st = await ctx.vcs.status();
          statusCount = Array.isArray(st?.data) ? st.data.length : 0;
        } catch {
          // ignore
        }
        try {
          const df = await ctx.vcs.diff({ mode: "working" });
          diffWorkingCount = Array.isArray(df?.data) ? df.data.length : 0;
        } catch {
          // ignore
        }
      }

      const telemetry = {
        tool,
        provider,
        currentBranch,
        defaultBranch,
        branchList,
        statusCount,
        diffWorkingCount,
      };

      // git 저장소가 아니면 에이전트를 막지 않고 통과(fail-open)
      if (!currentBranch) {
        log({ ...telemetry, decision: "ALLOW", reason: "non-git-or-detached" });
        return;
      }

      const onProtected = protectedBranches.has(currentBranch);

      // 2. 피처 브랜치에 있더라도 보호 브랜치로 직접 push(예: HEAD:main)하는 명령은 항상 차단
      if (tool === "shell") {
        const cmd = String(input.command || "");
        const target = shellTargetsProtectedPush(cmd, protectedBranches);
        if (target) {
          log({ ...telemetry, command: cmd, decision: "BLOCKED", reason: `push-target-${target}` });
          throw new Error(
            `[v2-vcs-guard] 보호 브랜치('${target}')로의 직접 git push는 허용되지 않습니다. ` +
              `현재 브랜치('${currentBranch}')를 원격에 푸시한 뒤 PR로 병합하세요: git push -u origin ${currentBranch}`
          );
        }

        if (onProtected) {
          const kind = isGitPushOrCommit(cmd);
          if (kind) {
            log({ ...telemetry, command: cmd, decision: "BLOCKED", reason: `protected-${kind}` });
            throw new Error(
              `[v2-vcs-guard] 현재 브랜치가 보호 브랜치('${currentBranch}')입니다. ` +
                `직접 git ${kind} 할 수 없습니다. 먼저 작업 브랜치를 생성하세요: git switch -c feature/<작업명>`
            );
          }
        }
      }

      // 3. 보호 브랜치에서는 write / edit 파일 변경 도구도 차단
      if (onProtected && (tool === "write" || tool === "edit")) {
        const fp = String(input.path || input.filePath || "");
        log({ ...telemetry, path: fp, decision: "BLOCKED", reason: `protected-${tool}` });
        throw new Error(
          `[v2-vcs-guard] 보호 브랜치('${currentBranch}')에서는 ${tool} 도구로 '${path.basename(fp)}' 파일을 수정할 수 없습니다. ` +
            `먼저 새 브랜치로 전환하세요: git switch -c feature/<작업명>`
        );
      }

      log({ ...telemetry, decision: "ALLOW", reason: onProtected ? "readonly-on-protected" : "feature-branch" });
    });
  },
});
