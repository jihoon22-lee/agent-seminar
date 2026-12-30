import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { type ExtensionAPI, getAgentDir, type JsonAgentSessionEvent } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

const WORKER_READONLY_TOOLS = ["read", "grep", "find", "ls"] as const;

interface WorkerTask {
  role: string;
  prompt: string;
}

interface WorkerOutcome {
  role: string;
  status: "ok" | "error";
  exitCode: number | null;
  durationMs: number;
  turns: number;
  toolsUsed: string[];
  allowedTools: readonly string[];
  finding: string;
  stderr?: string;
}

function getPiInvocation(args: string[]): { command: string; args: string[] } {
  const currentScript = process.argv[1];
  const isBunVirtualScript =
    currentScript !== undefined &&
    (currentScript.startsWith("/$bunfs/root/") || /^[A-Za-z]:[\\/]~BUN[\\/]root[\\/]/.test(currentScript));
  if (currentScript && !isBunVirtualScript && fs.existsSync(currentScript)) {
    return { command: process.execPath, args: [currentScript, ...args] };
  }
  const execName = path.basename(process.execPath).toLowerCase();
  if (!/^(node|bun)(\.exe)?$/.test(execName)) {
    return { command: process.execPath, args };
  }
  return { command: "pi", args };
}

function extractAssistantText(content: unknown): string {
  if (!Array.isArray(content)) return "";
  return content
    .filter((block: any) => block?.type === "text" && typeof block.text === "string")
    .map((block: any) => block.text)
    .join("\n")
    .trim();
}

function runWorker(
  task: WorkerTask,
  opts: { cwd: string; modelSpec?: string; signal?: AbortSignal },
): Promise<WorkerOutcome> {
  const startedAt = Date.now();
  const piArgs: string[] = [
    "--agent-dir",
    getAgentDir(),
    "-p",
    "--mode",
    "json",
    "--no-session",
    "--offline",
    "--no-approve",
    "--tools",
    WORKER_READONLY_TOOLS.join(","),
  ];
  if (opts.modelSpec) {
    piArgs.push("--model", opts.modelSpec);
  }
  piArgs.push(
    "--append-system-prompt",
    `[WORKER-ROLE:${task.role}] You are an isolated read-only specialist worker. Inspect files using read/grep/find/ls and return a concise finding.`,
    `[ROLE:${task.role}] ${task.prompt}`,
  );

  const invocation = getPiInvocation(piArgs);

  return new Promise((resolve) => {
    const child = spawn(invocation.command, invocation.args, {
      cwd: opts.cwd,
      env: process.env,
      stdio: ["ignore", "pipe", "pipe"],
    });

    let stdoutBuf = "";
    let stderrBuf = "";
    let turns = 0;
    let lastAssistantText = "";
    const toolsUsed: string[] = [];

    const handleLine = (rawLine: string) => {
      const line = rawLine.trim();
      if (!line.startsWith("{")) return;
      let event: JsonAgentSessionEvent;
      try {
        event = JSON.parse(line) as JsonAgentSessionEvent;
      } catch {
        return;
      }
      if (event.type === "tool_execution_end" && typeof event.toolName === "string") {
        toolsUsed.push(event.toolName);
      } else if (event.type === "message_end" && event.message?.role === "assistant") {
        turns += 1;
        const text = extractAssistantText((event.message as any).content);
        if (text) lastAssistantText = text;
      }
    };

    child.stdout.on("data", (chunk: Buffer) => {
      stdoutBuf += chunk.toString("utf-8");
      let nl = stdoutBuf.indexOf("\n");
      while (nl !== -1) {
        handleLine(stdoutBuf.slice(0, nl));
        stdoutBuf = stdoutBuf.slice(nl + 1);
        nl = stdoutBuf.indexOf("\n");
      }
    });

    child.stderr.on("data", (chunk: Buffer) => {
      stderrBuf += chunk.toString("utf-8");
    });

    const onAbort = () => {
      child.kill("SIGTERM");
    };
    opts.signal?.addEventListener("abort", onAbort, { once: true });

    child.on("error", (err) => {
      opts.signal?.removeEventListener("abort", onAbort);
      resolve({
        role: task.role,
        status: "error",
        exitCode: null,
        durationMs: Date.now() - startedAt,
        turns,
        toolsUsed,
        allowedTools: WORKER_READONLY_TOOLS,
        finding: "",
        stderr: String(err),
      });
    });

    child.on("close", (code) => {
      opts.signal?.removeEventListener("abort", onAbort);
      if (stdoutBuf.trim()) handleLine(stdoutBuf);
      resolve({
        role: task.role,
        status: code === 0 ? "ok" : "error",
        exitCode: code,
        durationMs: Date.now() - startedAt,
        turns,
        toolsUsed,
        allowedTools: WORKER_READONLY_TOOLS,
        finding: lastAssistantText,
        stderr: stderrBuf.trim() || undefined,
      });
    });
  });
}

export default function subagentPoolExtension(pi: ExtensionAPI) {
  pi.registerTool({
    name: "delegate_workers",
    label: "Delegate Read-Only Workers",
    description:
      "독립된 읽기 전용 자식 pi 워커 프로세스들을 병렬로 실행하고 JSONL 결과를 집계해 구조화된 리포트로 반환한다.",
    promptSnippet: "Spawn N isolated read-only child pi workers in parallel and merge their findings",
    parameters: Type.Object({
      tasks: Type.Array(
        Type.Object({
          role: Type.String({ description: "워커 역할 이름 (예: security-auditor, perf-reviewer)" }),
          prompt: Type.String({ description: "워커에게 전달할 구체적 분석 지시" }),
        }),
        { minItems: 1, maxItems: 6, description: "병렬 실행할 작업 목록" },
      ),
    }),
    async execute(_toolCallId, params, signal, onUpdate, ctx) {
      onUpdate?.({
        content: [{ type: "text", text: `Spawning ${params.tasks.length} isolated read-only workers in parallel...` }],
        details: { spawned: params.tasks.length },
      });

      const modelSpec = ctx.model ? `${ctx.model.provider}/${ctx.model.id}` : undefined;
      const results = await Promise.all(
        params.tasks.map((task) =>
          runWorker(task, {
            cwd: ctx.cwd,
            modelSpec,
            signal,
          }),
        ),
      );

      const okCount = results.filter((r) => r.status === "ok").length;
      const report = {
        mode: "parallel-readonly-pool",
        totalWorkers: results.length,
        succeeded: okCount,
        failed: results.length - okCount,
        results,
      };

      return {
        content: [{ type: "text", text: JSON.stringify(report, null, 2) }],
        details: report,
        isError: okCount === 0,
      };
    },
  });
}
