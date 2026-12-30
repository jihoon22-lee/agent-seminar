import fs from "node:fs";
import path from "node:path";

const DEFAULT_PROTECTED = ["main", "master"];

const SECRET_RULES: Array<[RegExp, string]> = [
  [/sk-live-[A-Za-z0-9]{8,}/g, "[REDACTED:API_KEY]"],
  [/ghp_[A-Za-z0-9]{12,}/g, "[REDACTED:GITHUB_PAT]"],
  [/AKIA[0-9A-Z]{16}/g, "[REDACTED:AWS_KEY]"],
  [/Bearer\s+[A-Za-z0-9._-]{12,}/g, "Bearer [REDACTED:TOKEN]"],
  [/OMP_INTERNAL_TOKEN_[A-Z0-9]{6,}/g, "[REDACTED:INTERNAL_TOKEN]"],
];

function getProtectedBranches(): Set<string> {
  const raw = process.env.OMP_PROTECTED_BRANCHES;
  if (!raw) return new Set(DEFAULT_PROTECTED);
  return new Set(
    raw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean),
  );
}

// OMP 19.8.11에서 `write`는 `{ path, content }`, `edit`은 `{ input: "@@:open <path>\n@@:find\n..." }`
// 패치 형식을 사용합니다. 두 형식을 모두 파싱해 대상 파일 경로 목록을 추출합니다.
function extractTargetPaths(toolName: string, input: any): string[] {
  const targets: string[] = [];
  if (typeof input?.path === "string" && input.path.trim()) {
    targets.push(input.path.trim());
  }
  if (toolName === "edit" && typeof input?.input === "string") {
    for (const line of input.input.split(/\r?\n/)) {
      const match = /^@@:open\s+(.+?)\s*$/.exec(line);
      if (match && match[1]) {
        targets.push(match[1].trim());
      }
    }
  }
  return Array.from(new Set(targets));
}

function redactText(text: string): { value: string; count: number } {
  let out = text;
  let count = 0;
  for (const [pattern, replacement] of SECRET_RULES) {
    out = out.replace(pattern, () => {
      count += 1;
      return replacement;
    });
  }
  return { value: out, count };
}

function redactRecursive(value: unknown, seen = new WeakSet<object>()): { value: unknown; count: number } {
  if (typeof value === "string") {
    return redactText(value);
  }
  if (Array.isArray(value)) {
    let total = 0;
    const mapped = value.map((item) => {
      const res = redactRecursive(item, seen);
      total += res.count;
      return res.value;
    });
    return { value: mapped, count: total };
  }
  if (value && typeof value === "object") {
    if (seen.has(value)) return { value, count: 0 };
    seen.add(value);
    let total = 0;
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
      const res = redactRecursive(v, seen);
      total += res.count;
      out[k] = res.value;
    }
    return { value: out, count: total };
  }
  return { value, count: 0 };
}

export default function branchAndFormatGuard(pi: any) {
  const pendingTargets = new Map<string, string[]>();

  async function currentBranch(): Promise<string> {
    try {
      const res = await pi.exec("git", ["rev-parse", "--abbrev-ref", "HEAD"]);
      return res.code === 0 ? String(res.stdout || "").trim() : "";
    } catch {
      return "";
    }
  }

  // 1. tool_call: 보호 브랜치(main/master)에서 write/edit 차단 + pi.events 발행
  pi.on("tool_call", async (event: any) => {
    if (event.toolName !== "write" && event.toolName !== "edit") {
      return;
    }
    const targets = extractTargetPaths(event.toolName, event.input);
    const branch = await currentBranch();
    const protectedBranches = getProtectedBranches();

    if (branch && protectedBranches.has(branch)) {
      pi.events.emit("guard:event", {
        kind: "branch_blocked",
        toolName: event.toolName,
        branch,
        targets,
      });
      return {
        block: true,
        reason: `[vcs-guard] 보호 브랜치(${branch})에서는 ${event.toolName}(${targets.join(", ") || "unknown"})를 실행할 수 없습니다. feature/* 브랜치로 전환하세요.`,
      };
    }

    if (event.toolCallId) {
      pendingTargets.set(String(event.toolCallId), targets);
    }
    pi.events.emit("guard:event", {
      kind: "branch_allowed",
      toolName: event.toolName,
      branch: branch || "no-git",
      targets,
    });
  });

  // 2. tool_result: 재귀 시크릿 마스킹 + Python(ast.parse, -B) / JSON(JSON.parse) 문법 검증
  pi.on("tool_result", async (event: any, ctx: any) => {
    let modified = false;

    // 2a. content 및 details 재귀 시크릿 마스킹
    const contentRes = redactRecursive(event.content || []);
    const detailsRes = event.details !== undefined ? redactRecursive(event.details) : { value: undefined, count: 0 };
    const totalRedacted = contentRes.count + detailsRes.count;

    const nextContent: any[] = Array.isArray(contentRes.value) ? [...(contentRes.value as any[])] : [];
    if (totalRedacted > 0) {
      modified = true;
      pi.events.emit("guard:event", {
        kind: "secret_redacted",
        toolName: event.toolName,
        redactedCount: totalRedacted,
      });
    }

    // 2b. write/edit 성공 결과에 대한 Python/JSON 문법 검증
    const callKey = event.toolCallId ? String(event.toolCallId) : "";
    const targets =
      (callKey ? pendingTargets.get(callKey) : undefined) ?? extractTargetPaths(event.toolName, event.input);
    if (callKey) pendingTargets.delete(callKey);

    if ((event.toolName === "write" || event.toolName === "edit") && !event.isError && targets.length > 0) {
      const baseDir = ctx?.cwd || process.cwd();
      const feedbackLines: string[] = [];

      for (const rawTarget of targets) {
        const absPath = path.isAbsolute(rawTarget) ? rawTarget : path.resolve(baseDir, rawTarget);
        const relPath = path.relative(baseDir, absPath) || rawTarget;
        if (!fs.existsSync(absPath)) continue;

        if (absPath.endsWith(".py")) {
          const checkScript =
            "import ast, pathlib, sys; ast.parse(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'), filename=sys.argv[1])";
          // `-B` 옵션으로 __pycache__ 생성을 원천 차단합니다.
          const res = await pi.exec("python3", ["-B", "-c", checkScript, absPath]);
          if (res.code === 0) {
            feedbackLines.push(`[FORMAT-GUARD:OK] ${relPath} (python ast.parse passed)`);
            pi.events.emit("guard:event", {
              kind: "lint_ok",
              toolName: event.toolName,
              file: relPath,
              language: "python",
            });
          } else {
            const detail = String(res.stderr || res.stdout || "SyntaxError").trim().split(/\r?\n/).slice(-2).join(" | ");
            feedbackLines.push(`[FORMAT-GUARD:ERROR] ${relPath} (python): ${detail}`);
            pi.events.emit("guard:event", {
              kind: "lint_error",
              toolName: event.toolName,
              file: relPath,
              language: "python",
              detail,
            });
          }
        } else if (absPath.endsWith(".json")) {
          try {
            JSON.parse(fs.readFileSync(absPath, "utf-8"));
            feedbackLines.push(`[FORMAT-GUARD:OK] ${relPath} (JSON.parse passed)`);
            pi.events.emit("guard:event", {
              kind: "lint_ok",
              toolName: event.toolName,
              file: relPath,
              language: "json",
            });
          } catch (err: any) {
            const detail = String(err?.message || err);
            feedbackLines.push(`[FORMAT-GUARD:ERROR] ${relPath} (json): ${detail}`);
            pi.events.emit("guard:event", {
              kind: "lint_error",
              toolName: event.toolName,
              file: relPath,
              language: "json",
              detail,
            });
          }
        }
      }

      if (feedbackLines.length > 0) {
        modified = true;
        nextContent.push({ type: "text", text: "\n" + feedbackLines.join("\n") });
      }
    }

    if (modified) {
      return {
        content: nextContent,
        ...(event.details !== undefined ? { details: detailsRes.value } : {}),
      };
    }
  });
}
