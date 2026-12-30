import { Plugin } from "@opencode/plugin";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const TARGET_EXTS = new Set([".py", ".json"]);

interface FileCheckRecord {
  file: string;
  totalChecks: number;
  issueChecks: number;
  cleanChecks: number;
  lastStatus: "clean" | "issues";
  lastIssues: string[];
  history: Array<{ tool: string; status: "clean" | "issues"; issueCount: number }>;
}

function appendFeedback(ev: any, feedback: string): void {
  if (!ev.result) return;
  if (Array.isArray(ev.result.content)) {
    const textPart = ev.result.content.find((p: any) => p?.type === "text" && typeof p.text === "string");
    if (textPart) {
      textPart.text = `${textPart.text}\n\n${feedback}`;
      return;
    }
    ev.result.content.push({ type: "text", text: feedback });
  }
}

export default Plugin.define({
  id: "v2-check-on-save-storage",
  async setup(ctx: any) {
    const dir = ctx.location.directory;
    const validator = path.join(dir, "scripts", "validate_file.py");
    const logPath = path.join(dir, "logs", "storage-audit.jsonl");

    const writeLog = (entry: Record<string, unknown>) => {
      fs.mkdirSync(path.dirname(logPath), { recursive: true });
      fs.appendFileSync(logPath, JSON.stringify(entry) + "\n", "utf-8");
    };

    // 실행 시작 시 기존 저장소 상태를 scan({ prefix })로 확인해 둔다.
    try {
      const initial = await ctx.storage.scan({ prefix: "file:" });
      writeLog({
        kind: "boot.scan",
        trackedFiles: Array.isArray(initial?.entries) ? initial.entries.map((e: any) => e.key) : [],
      });
    } catch (err) {
      writeLog({ kind: "boot.scan.error", error: String(err) });
    }

    // write / edit 직후 자동 문법·린트 검사 수행 + ctx.storage 영속 이력 갱신
    // 주의: execute.after에서 예외를 던지면 디스크에는 이미 저장됐는데 모델만 실패로 오인하므로 절대 throw하지 않는다.
    await ctx.tool.hook("execute.after", async (ev: any) => {
      try {
        const tool = String(ev.tool || "");
        if (tool !== "write" && tool !== "edit") return;
        if (ev.status === "error") return;

        const rawPath = String(ev.input?.path || ev.input?.filePath || "");
        if (!rawPath) return;
        const absPath = path.isAbsolute(rawPath) ? rawPath : path.resolve(dir, rawPath);
        const ext = path.extname(absPath).toLowerCase();
        if (!TARGET_EXTS.has(ext)) return;
        if (!fs.existsSync(absPath) || !fs.existsSync(validator)) return;

        const proc = spawnSync("python3", [validator, absPath], {
          cwd: dir,
          encoding: "utf-8",
          timeout: 5000,
        });
        if (proc.error || (proc.status !== 0 && proc.status !== 1)) {
          writeLog({ kind: "validator.skip", file: rawPath, status: proc.status, error: String(proc.error || proc.stderr || "") });
          return;
        }

        const relPath = path.relative(dir, absPath).split(path.sep).join("/");
        const issues =
          proc.status === 1
            ? String(proc.stdout || "")
                .split(/\r?\n/)
                .map((s) => s.trim())
                .filter(Boolean)
            : [];
        const status: "clean" | "issues" = issues.length > 0 ? "issues" : "clean";

        // ctx.storage.get / set 으로 파일별 누적 검사 통계와 이력을 영속화
        const key = `file:${relPath}`;
        const prev = (await ctx.storage.get(key)) as FileCheckRecord | undefined;
        const next: FileCheckRecord = {
          file: relPath,
          totalChecks: (prev?.totalChecks ?? 0) + 1,
          issueChecks: (prev?.issueChecks ?? 0) + (status === "issues" ? 1 : 0),
          cleanChecks: (prev?.cleanChecks ?? 0) + (status === "clean" ? 1 : 0),
          lastStatus: status,
          lastIssues: issues,
          history: [...(prev?.history ?? []), { tool, status, issueCount: issues.length }].slice(-10),
        };
        await ctx.storage.set(key, next);

        // ctx.storage.scan({ prefix: "file:" })로 전체 검사 이력 스냅샷 기록
        const scanned = await ctx.storage.scan({ prefix: "file:" });
        const entries = Array.isArray(scanned?.entries) ? scanned.entries : [];
        writeLog({
          kind: "check.after",
          tool,
          file: relPath,
          status,
          issues,
          record: next,
          totalTrackedFiles: entries.length,
          scannedKeys: entries.map((e: any) => e.key),
        });

        // 모델이 다음 턴에 즉시 수정할 수 있도록 ev.result.content에 진단 결과를 덧붙인다.
        if (status === "issues") {
          const lines = issues.map((i) => `- ${i}`).join("\n");
          appendFeedback(
            ev,
            `[auto-check] ${relPath}: 문제 ${issues.length}건 발견 (누적 검사 ${next.totalChecks}회 · 이슈 ${next.issueChecks}회). 다음 단계에서 수정하세요:\n${lines}`
          );
        } else {
          appendFeedback(
            ev,
            `[auto-check] ${relPath}: 문제 없음 (누적 검사 ${next.totalChecks}회 · 정상 ${next.cleanChecks}회)`
          );
        }
      } catch (err) {
        writeLog({ kind: "hook.error", error: String(err) });
      }
    });
  },
});
