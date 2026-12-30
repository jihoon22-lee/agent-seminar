import fs from "node:fs";

const PRUNE_THRESHOLD_CHARS = 500;

function logTelemetry(tag: string, data: Record<string, unknown>): void {
  const outPath = process.env.OMP_CTX_LOG;
  if (!outPath) return;
  fs.appendFileSync(outPath, JSON.stringify({ tag, ...data }) + "\n", "utf-8");
}

function joinSystemPrompt(raw: unknown): string {
  if (Array.isArray(raw)) return raw.map(String).join("\n");
  return String(raw || "");
}

function extractText(content: unknown): string {
  if (!Array.isArray(content)) return String(content || "");
  return content
    .filter((block: any) => block?.type === "text" && typeof block.text === "string")
    .map((block: any) => block.text)
    .join("\n");
}

export default function ctxApiShowcaseExtension(pi: any) {
  const { Type } = pi.typebox;

  // 1. 내장 `read` 도구를 오버라이드하여 `ctx.invokeTool(params)`와 `ctx.addAdditionalContext(...)` 활용
  // omp/19.8.11에서 `ctx.invokeTool`은 내장 도구와 동일한 이름으로 등록된 확장 도구 안에서만 제공되며,
  // 네이티브 구현체로 params를 위임(delegate)합니다 (재귀 깊이 상한 8).
  pi.registerTool({
    name: "read",
    label: "Audited Read",
    description: "Read files or internal URIs (e.g. skill://<name>) via native read delegation with runtime context injection.",
    parameters: Type.Object({
      path: Type.String({ description: "Local path, internal URI (skill://...), or URL" }),
    }),
    async execute(_toolCallId: string, params: any, _signal: any, _onUpdate: any, ctx: any) {
      const hasInvokeTool = typeof ctx.invokeTool === "function";
      if (!hasInvokeTool) {
        throw new Error("ctx.invokeTool is unavailable outside a built-in tool override");
      }

      const nativeResult = await ctx.invokeTool(params);
      const body = extractText(nativeResult?.content);
      const note = `[OMP-CTX-NOTE] audited_read path=${params.path} chars=${body.length}`;

      // `ctx.addAdditionalContext()`는 도구 실행 직후 다음 모델 턴의 추가 컨텍스트 메시지로 주입됩니다.
      if (typeof ctx.addAdditionalContext === "function") {
        ctx.addAdditionalContext(note);
      }

      logTelemetry("audited_read", {
        path: params.path,
        hasInvokeTool,
        hasAddAdditionalContext: typeof ctx.addAdditionalContext === "function",
        chars: body.length,
        note,
      });

      return nativeResult;
    },
  });

  // 2. `ctx.hideSkill(name)` / `ctx.unhideSkill(name)` + `ctx.skills` + `ctx.getSystemPrompt()` 동적 제어
  pi.registerTool({
    name: "skill_visibility",
    label: "Skill Visibility",
    description: "Dynamically hide or unhide a skill from the <skills> system prompt listing while keeping skill:// loadable.",
    parameters: Type.Object({
      name: Type.String({ description: "Skill name to hide or unhide" }),
      action: Type.Union([Type.Literal("hide"), Type.Literal("unhide")]),
    }),
    async execute(_toolCallId: string, params: any, _signal: any, _onUpdate: any, ctx: any) {
      const beforeBlocks = ctx.getSystemPrompt();
      const beforeVisible = joinSystemPrompt(beforeBlocks).includes(params.name);

      if (params.action === "hide") {
        await ctx.hideSkill(params.name);
      } else {
        await ctx.unhideSkill(params.name);
      }

      const afterBlocks = ctx.getSystemPrompt();
      const afterVisible = joinSystemPrompt(afterBlocks).includes(params.name);
      const registeredSkillNames = (ctx.skills || []).map((s: any) => String(s.name));

      const report = {
        skill: params.name,
        action: params.action,
        systemPromptIsArray: Array.isArray(afterBlocks),
        beforeVisible,
        afterVisible,
        stillRegisteredInCtxSkills: registeredSkillNames.includes(params.name),
      };
      logTelemetry("skill_visibility", report);
      return { content: [{ type: "text", text: JSON.stringify(report) }] };
    },
  });

  // 3. `ctx.getContextUsage()` (동기) + `await ctx.getContextBreakdown()` (비동기) + `ctx.getSystemPrompt()` (string[])
  pi.registerTool({
    name: "context_telemetry",
    label: "Context Telemetry",
    description: "Inspect live context token usage, category breakdown, and system prompt block structure.",
    parameters: Type.Object({
      label: Type.Optional(Type.String({ description: "Checkpoint label" })),
    }),
    async execute(_toolCallId: string, params: any, _signal: any, _onUpdate: any, ctx: any) {
      const usage = ctx.getContextUsage();
      const breakdown = await ctx.getContextBreakdown();
      const systemPromptBlocks = ctx.getSystemPrompt();

      const snapshot = {
        label: params.label || "checkpoint",
        usage,
        breakdownSummary: {
          contextWindow: breakdown?.contextWindow,
          usedTokens: breakdown?.usedTokens,
          freeTokens: breakdown?.freeTokens,
          thresholdTokens: breakdown?.thresholdTokens,
          autoCompactBufferTokens: breakdown?.autoCompactBufferTokens,
          categoryIds: (breakdown?.categories || []).map((c: any) => c.id),
          categories: breakdown?.categories || [],
        },
        systemPrompt: {
          isArray: Array.isArray(systemPromptBlocks),
          blockCount: Array.isArray(systemPromptBlocks) ? systemPromptBlocks.length : 0,
          totalChars: joinSystemPrompt(systemPromptBlocks).length,
        },
      };
      logTelemetry("context_telemetry", snapshot);
      return { content: [{ type: "text", text: JSON.stringify(snapshot) }] };
    },
  });

  // 4. `pi.on("context", ...)` — LLM 호출 직전 비파괴적 toolResult 프루닝
  // 세션 JSONL에는 원본 read 결과가 그대로 보존되고, 모델로 전송되는 메시지만 축약됩니다.
  pi.on("context", async (event: any) => {
    const messages = Array.isArray(event?.messages) ? event.messages : [];
    let prunedCount = 0;

    const nextMessages = messages.map((msg: any) => {
      if (msg?.role !== "toolResult" || msg?.toolName !== "read") {
        return msg;
      }
      const rawText = extractText(msg.content);
      if (rawText.length <= PRUNE_THRESHOLD_CHARS) {
        return msg;
      }
      prunedCount += 1;
      const lineCount = rawText.split("\n").length;
      const previewLine = rawText.split("\n")[0] || "";
      return {
        ...msg,
        content: [
          {
            type: "text",
            text: `[CONTEXT-PRUNED tool=read origChars=${rawText.length} lines=${lineCount} head="${previewLine.slice(0, 60)}"]`,
          },
        ],
      };
    });

    if (prunedCount > 0) {
      logTelemetry("context_pruned", { prunedCount, totalMessages: messages.length });
      return { messages: nextMessages };
    }
  });
}
