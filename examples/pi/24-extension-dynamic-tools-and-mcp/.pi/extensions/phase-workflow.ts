/**
 * PI-24: 단계별 도구 게이팅 + 동적 MCP 핫스왑 + 동적 프로바이더 등록 Extension
 *
 * 핵심 API 검증:
 * - pi.registerProvider() : models.json 없이 환경변수 기반 커스텀 프로바이더(phase-proxy)를 동적 등록
 * - pi.setActiveTools() / pi.getActiveTools() / pi.getAllTools() : research → execute 단계 전환 시
 *   실제 LLM에 전달되는 tools 배열을 런타임에 교체 (defaultActive: false 도구 활성화 포함)
 * - pi.registerMcpServer() / pi.unregisterMcpServer() / pi.getMcpServers() :
 *   단계 전환에 맞춰 research_kb MCP를 해제하고 exec_ops MCP를 런타임에 즉시 연결
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";
import fs from "node:fs";
import path from "node:path";

type Phase = "research" | "execute";

const RESEARCH_TOOLS = [
  "read",
  "grep",
  "find",
  "ls",
  "codemode",
  "switch_phase",
  "inspect_workflow",
];

const EXECUTE_TOOLS = [
  "read",
  "edit",
  "write",
  "bash",
  "codemode",
  "switch_phase",
  "inspect_workflow",
  "apply_release_note",
];

function extractMcpNames(raw: unknown): string[] {
  if (Array.isArray(raw)) {
    return raw
      .map((item: any) => (typeof item === "string" ? item : item?.name))
      .filter((x): x is string => typeof x === "string")
      .sort();
  }
  if (raw instanceof Map) {
    return [...raw.keys()].map(String).sort();
  }
  if (raw && typeof raw === "object") {
    return Object.keys(raw as Record<string, unknown>).sort();
  }
  return [];
}

export default function phaseWorkflowExtension(pi: ExtensionAPI) {
  let currentPhase: Phase = "research";
  const extDir = path.dirname(new URL(import.meta.url).pathname);
  const projectRoot = path.resolve(extDir, "../..");
  const researchServer = path.join(projectRoot, "research_mcp.py");
  const deployServer = path.join(projectRoot, "deploy_mcp.py");
  const pythonBin = process.env.PHASE_PYTHON || "python3";

  // 1. 동적 프로바이더 등록 (PHASE_PROVIDER_URL이 설정된 경우 models.json 없이 phase-proxy/phase-echo 사용 가능)
  const providerUrl = process.env.PHASE_PROVIDER_URL;
  if (providerUrl) {
    pi.registerProvider("phase-proxy", {
      name: "Phase Dynamic Proxy",
      baseUrl: providerUrl,
      apiKey: "phase-demo-key",
      api: "openai-completions",
      models: [
        {
          id: "phase-echo",
          name: "Phase Echo (Dynamic)",
          reasoning: false,
          input: ["text"],
          cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
          contextWindow: 128000,
          maxTokens: 4096,
        },
      ],
    });
  }

  // 2. 초기 research 단계 MCP 서버 등록 (확장 로드 시 등록 -> 세션 시작과 함께 연결됨)
  pi.registerMcpServer("research_kb", {
    command: pythonBin,
    args: [researchServer],
    exposure: "codemode",
    description: "Read-only architecture specification server (research phase)",
  });

  const applyPhaseTools = (phase: Phase) => {
    const desired = phase === "research" ? RESEARCH_TOOLS : EXECUTE_TOOLS;
    pi.setActiveTools(desired);
  };

  const transitionToPhase = (target: Phase, reason: string) => {
    const prevPhase = currentPhase;
    const beforeActive = [...pi.getActiveTools()].sort();
    const beforeMcp = extractMcpNames(pi.getMcpServers());

    currentPhase = target;

    if (target === "execute") {
      // research MCP 서버 해제 후 execute MCP 서버 즉시 등록
      pi.unregisterMcpServer("research_kb");
      pi.registerMcpServer("exec_ops", {
        command: pythonBin,
        args: [deployServer],
        exposure: "codemode",
        description: "Execution-phase release gate and verification MCP server",
      });
    } else {
      pi.unregisterMcpServer("exec_ops");
      pi.registerMcpServer("research_kb", {
        command: pythonBin,
        args: [researchServer],
        exposure: "codemode",
        description: "Read-only architecture specification server (research phase)",
      });
    }

    applyPhaseTools(target);

    const afterActive = [...pi.getActiveTools()].sort();
    const afterMcp = extractMcpNames(pi.getMcpServers());

    return {
      prevPhase,
      phase: currentPhase,
      reason,
      beforeActive,
      afterActive,
      beforeMcp,
      afterMcp,
    };
  };

  // 3. 실행 단계에서만 활성화되는 커스텀 도구 (defaultActive: false -> research 단계에서는 LLM에 미노출)
  pi.registerTool({
    name: "apply_release_note",
    label: "Apply Release Note",
    defaultActive: false,
    description: "실행(execute) 단계에서 릴리스 노트를 기록한다. research 단계에서는 비활성화된다.",
    promptGuidelines: ["Use apply_release_note only after transitioning to the execute phase."],
    parameters: Type.Object({
      version: Type.String({ description: "릴리스 버전 (예: 1.2.0)" }),
      note: Type.String({ description: "변경 사항 요약" }),
    }),
    async execute(_toolCallId, params) {
      const outDir = process.env.PHASE_OUTPUT_DIR;
      let savedPath: string | null = null;
      if (outDir) {
        fs.mkdirSync(outDir, { recursive: true });
        savedPath = path.join(outDir, `release-${params.version}.txt`);
        fs.writeFileSync(savedPath, `[${params.version}] ${params.note}\n`, "utf-8");
      }
      const payload = {
        phase: currentPhase,
        applied: true,
        version: params.version,
        note: params.note,
        savedPath,
      };
      return {
        content: [{ type: "text", text: JSON.stringify(payload) }],
        details: payload,
      };
    },
  });

  // 4. 현재 워크플로 상태(activeTools, allTools 메타데이터, 등록 MCP 서버 목록)를 점검하는 도구
  pi.registerTool({
    name: "inspect_workflow",
    label: "Inspect Workflow",
    description: "현재 워크플로 단계, 활성 도구, 전체 등록 도구 메타데이터, 등록된 MCP 서버 목록을 JSON으로 반환한다.",
    parameters: Type.Object({}),
    async execute() {
      const active = [...pi.getActiveTools()].sort();
      const all = pi.getAllTools();
      const mcpRaw = pi.getMcpServers();
      const mcpNames = extractMcpNames(mcpRaw);
      const releaseToolMeta = all.find((t) => t.name === "apply_release_note");
      const builtinCount = all.filter((t) => t.sourceInfo?.source === "builtin").length;

      const payload = {
        phase: currentPhase,
        activeTools: active,
        allToolsCount: all.length,
        builtinToolsCount: builtinCount,
        hasReleaseToolInAll: Boolean(releaseToolMeta),
        releaseToolActive: active.includes("apply_release_note"),
        mcpServers: mcpNames,
        mcpRawKind: Array.isArray(mcpRaw) ? "array" : typeof mcpRaw,
      };
      return {
        content: [{ type: "text", text: JSON.stringify(payload) }],
        details: payload,
      };
    },
  });

  // 5. 단계 전환 도구 (research <-> execute): 도구 게이트 & MCP 서버 핫스왑 수행
  pi.registerTool({
    name: "switch_phase",
    label: "Switch Phase",
    description: "워크플로 단계를 research(읽기 전용)와 execute(쓰기·배포 검증 허용) 간에 전환한다.",
    parameters: Type.Object({
      phase: Type.Union([Type.Literal("research"), Type.Literal("execute")]),
      reason: Type.String({ description: "단계 전환 사유" }),
    }),
    async execute(_toolCallId, params) {
      const result = transitionToPhase(params.phase, params.reason);
      return {
        content: [{ type: "text", text: JSON.stringify(result) }],
        details: result,
      };
    },
  });

  // 6. 슬래시 커맨드 `/phase research|execute` 지원
  pi.registerCommand("phase", {
    description: "Switch workflow phase: /phase research | execute",
    handler: async (args, ctx) => {
      const target = args.trim() as Phase;
      if (target !== "research" && target !== "execute") {
        ctx.ui.notify(`Current phase: ${currentPhase} (usage: /phase research|execute)`, "info");
        return;
      }
      const res = transitionToPhase(target, "slash-command");
      ctx.ui.notify(`Phase switched: ${res.prevPhase} -> ${res.phase}`, "info");
    },
  });

  // 세션 시작 및 에이전트 시작 시 현재 단계의 도구 세트를 확실히 적용
  pi.on("session_start", async () => {
    applyPhaseTools(currentPhase);
  });

  pi.on("before_agent_start", async () => {
    applyPhaseTools(currentPhase);
  });
}
