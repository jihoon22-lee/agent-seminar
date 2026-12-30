import fs from "node:fs";

const RESEARCH_TOOLS = ["read", "grep", "glob", "spec_inspect", "phase_transition"];
const IMPLEMENT_TOOLS = ["read", "grep", "glob", "write", "edit", "bash", "spec_inspect", "phase_transition"];

type Phase = "research" | "implement";

interface PhaseEntryData {
  phase: Phase;
  reason: string;
  ticket: string;
  notes?: string[];
  source: "tool" | "command";
}

function normalizePhase(raw: unknown): Phase {
  return String(raw || "").trim().toLowerCase() === "implement" ? "implement" : "research";
}

function toolsForPhase(phase: Phase): string[] {
  return phase === "implement" ? [...IMPLEMENT_TOOLS] : [...RESEARCH_TOOLS];
}

function logEvent(tag: string, payload: Record<string, unknown>): void {
  const outPath = process.env.OMP_PHASE_LOG;
  if (!outPath) return;
  fs.appendFileSync(outPath, JSON.stringify({ tag, ...payload }) + "\n", "utf-8");
}

function readBranchTransitions(ctx: any): PhaseEntryData[] {
  const branch = ctx?.sessionManager?.getBranch?.() ?? [];
  return branch
    .filter((entry: any) => entry?.type === "custom" && entry?.customType === "workflow-phase" && entry?.data)
    .map((entry: any) => entry.data as PhaseEntryData);
}

// `pi.typebox`와 `pi.zod`는 omp에 내장된 스키마 라이브러리 네임스페이스입니다(npm 설치 불필요).
export default function phaseWorkflowExtension(pi: any) {
  const { Type } = pi.typebox;
  const { z } = pi.zod;

  let currentPhase: Phase = "research";

  async function applyPhase(phase: Phase): Promise<string[]> {
    currentPhase = phase;
    await pi.setActiveTools(toolsForPhase(phase));
    return pi.getActiveTools();
  }

  // 1. CLI 플래그 등록 (`--workflow-phase research|implement`)
  // 주의: pi.getFlag()는 확장 팩토리 본문이 아니라 session_start 이후 핸들러에서 읽어야 CLI 값이 반영됩니다.
  pi.registerFlag("workflow-phase", {
    type: "string",
    default: "research",
    description: "Initial workflow phase (research or implement)",
  });

  // 2. 커스텀 슬래시 명령 등록 (`/phase research` 또는 `/phase implement`)
  pi.registerCommand("phase", {
    description: "Inspect or switch workflow phase and persist it to the session branch",
    async handler(args: string, ctx: any) {
      const trimmed = String(args || "").trim();
      const target: Phase = trimmed ? normalizePhase(trimmed.split(/\s+/)[0]) : currentPhase;
      const entry: PhaseEntryData = {
        phase: target,
        reason: trimmed ? `slash-command:/phase ${trimmed}` : "slash-command:inspect",
        ticket: "CLI-CMD",
        source: "command",
      };
      pi.appendEntry("workflow-phase", entry);
      const activeTools = await applyPhase(target);
      const history = readBranchTransitions(ctx);
      logEvent("command_phase", {
        args: trimmed,
        phase: target,
        activeTools,
        historyCount: history.length,
      });
    },
  });

  // 3. 커스텀 도구 A: 내장 `pi.typebox` 스키마 (node_modules 불필요)
  pi.registerTool({
    name: "spec_inspect",
    label: "Spec Inspect",
    description: "Inspect current workflow phase, active/all tool surfaces, flags, commands, and persisted session history.",
    parameters: Type.Object({
      target: Type.String({ description: "Target spec or module identifier to inspect" }),
      depth: Type.Optional(Type.Number({ description: "Inspection depth (1-5)" })),
      includeHistory: Type.Optional(Type.Boolean({ description: "Include persisted workflow-phase branch entries" })),
    }),
    async execute(_toolCallId: string, params: any, _signal: any, _onUpdate: any, ctx: any) {
      const history = readBranchTransitions(ctx);
      const activeTools: string[] = pi.getActiveTools();
      const allTools: Array<{ name: string }> = pi.getAllTools();
      const commandNames: string[] = (pi.getCommands() || []).map((c: any) => String(c.name));

      const snapshot = {
        target: params.target,
        depth: params.depth ?? 1,
        currentPhase,
        flagValue: pi.getFlag("workflow-phase"),
        activeTools,
        allToolsCount: allTools.length,
        hasWriteTool: activeTools.includes("write"),
        hasEditTool: activeTools.includes("edit"),
        hasPhaseCommand: commandNames.includes("phase"),
        savedTransitions: history.length,
        ...(params.includeHistory !== false ? { history } : {}),
      };
      logEvent("tool_spec_inspect", snapshot);
      return {
        content: [{ type: "text", text: JSON.stringify(snapshot) }],
      };
    },
  });

  // 4. 커스텀 도구 B: 내장 `pi.zod` 스키마 (node_modules 불필요)
  pi.registerTool({
    name: "phase_transition",
    label: "Phase Transition",
    description: "Transition between read-only research phase and write-enabled implement phase, updating active tools mid-session.",
    parameters: z.object({
      phase: z.enum(["research", "implement"]),
      reason: z.string(),
      ticket: z.string(),
      notes: z.array(z.string()).optional(),
    }),
    async execute(_toolCallId: string, params: any) {
      const nextPhase = normalizePhase(params.phase);
      const entry: PhaseEntryData = {
        phase: nextPhase,
        reason: String(params.reason),
        ticket: String(params.ticket),
        notes: Array.isArray(params.notes) ? params.notes.map(String) : undefined,
        source: "tool",
      };
      pi.appendEntry("workflow-phase", entry);
      const activeTools = await applyPhase(nextPhase);
      const result = {
        transitionedTo: nextPhase,
        ticket: entry.ticket,
        reason: entry.reason,
        activeTools,
      };
      logEvent("tool_phase_transition", result);
      return {
        content: [{ type: "text", text: JSON.stringify(result) }],
      };
    },
  });

  // 5. 세션 시작 시 브랜치 기록 복원 -> 없으면 CLI 플래그 기본값 적용
  pi.on("session_start", async (_event: any, ctx: any) => {
    const history = readBranchTransitions(ctx);
    const flagPhase = normalizePhase(pi.getFlag("workflow-phase"));
    const restoredFromBranch = history.length > 0;
    const effectivePhase: Phase = restoredFromBranch ? normalizePhase(history[history.length - 1].phase) : flagPhase;
    const activeTools = await applyPhase(effectivePhase);
    logEvent("session_start", {
      flagPhase,
      restoredFromBranch,
      savedCount: history.length,
      effectivePhase,
      activeTools,
      allToolsCount: pi.getAllTools().length,
      registeredCommands: (pi.getCommands() || [])
        .map((c: any) => String(c.name))
        .filter((name: string) => name === "phase"),
    });
  });
}
