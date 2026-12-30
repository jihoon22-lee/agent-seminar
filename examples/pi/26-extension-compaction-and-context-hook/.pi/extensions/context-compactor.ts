/**
 * PI-26: Context Pruning (`context`), Custom Compaction (`session_before_compact`),
 * and Branch-Scoped Persistent State (`pi.appendEntry` + `session_start` getBranch).
 */
import {
	convertToLlm,
	serializeConversation,
	type ExtensionAPI,
	type ExtensionContext,
} from "@earendil-works/pi-coding-agent";

const DEFAULT_PRUNE_THRESHOLD = 600;

interface PersistedState {
	prunedCallIds: string[];
	compactionCount: number;
	seenTools: string[];
	lastFromExtension: boolean;
}

function getPruneThreshold(): number {
	const raw = process.env.PI_PRUNE_THRESHOLD_CHARS;
	if (!raw) return DEFAULT_PRUNE_THRESHOLD;
	const n = Number.parseInt(raw, 10);
	return Number.isFinite(n) && n > 0 ? n : DEFAULT_PRUNE_THRESHOLD;
}

function extractText(content: unknown): string {
	if (typeof content === "string") return content;
	if (!Array.isArray(content)) return "";
	return content
		.filter((part): part is { type: "text"; text: string } => Boolean(part && part.type === "text" && typeof part.text === "string"))
		.map((part) => part.text)
		.join("\n");
}

export default function (pi: ExtensionAPI) {
	let prunedCallIds = new Set<string>();
	let compactionCount = 0;
	let seenTools = new Set<string>();
	let lastFromExtension = false;
	let restoredFromBranch = false;

	const snapshot = (): PersistedState => ({
		prunedCallIds: [...prunedCallIds].sort(),
		compactionCount,
		seenTools: [...seenTools].sort(),
		lastFromExtension,
	});

	const reconstructFromBranch = (ctx: ExtensionContext) => {
		prunedCallIds = new Set<string>();
		compactionCount = 0;
		seenTools = new Set<string>();
		lastFromExtension = false;
		restoredFromBranch = false;

		for (const entry of ctx.sessionManager.getBranch()) {
			if (entry.type === "custom" && entry.customType === "custom-state") {
				const data = entry.data as Partial<PersistedState> | undefined;
				if (!data) continue;
				restoredFromBranch = true;
				if (Array.isArray(data.prunedCallIds)) {
					prunedCallIds = new Set(data.prunedCallIds.map(String));
				}
				if (typeof data.compactionCount === "number") {
					compactionCount = data.compactionCount;
				}
				if (Array.isArray(data.seenTools)) {
					seenTools = new Set(data.seenTools.map(String));
				}
				if (typeof data.lastFromExtension === "boolean") {
					lastFromExtension = data.lastFromExtension;
				}
			}
		}
	};

	// 1) Reconstruct custom extension state from the active branch on session start / tree switch
	pi.on("session_start", async (_event, ctx) => {
		reconstructFromBranch(ctx);
	});

	pi.on("session_tree", async (_event, ctx) => {
		reconstructFromBranch(ctx);
	});

	// Expose restored state to the turn's system prompt so downstream behavior & tests can inspect it
	pi.on("before_agent_start", async (event) => {
		const tag = `[CUSTOM-STATE restored=${restoredFromBranch} pruned=${prunedCallIds.size} compactions=${compactionCount} fromExt=${lastFromExtension} tools=${[...seenTools].sort().join(",") || "none"}]`;
		return {
			systemPrompt: `${event.systemPrompt}\n\n${tag}`,
		};
	});

	// Track executed tools and persist state into the session tree via appendEntry
	pi.on("tool_execution_end", async (event) => {
		seenTools.add(event.toolName);
		pi.appendEntry("custom-state", snapshot());
	});

	// 2) Non-destructive context pruning: compress older oversized toolResult messages
	//    while preserving the most recent toolResult in full.
	pi.on("context", async (event) => {
		const threshold = getPruneThreshold();
		const toolResultIndices: number[] = [];
		for (let i = 0; i < event.messages.length; i++) {
			if (event.messages[i]?.role === "toolResult") {
				toolResultIndices.push(i);
			}
		}

		// Keep the newest toolResult untouched; only prune older oversized ones
		if (toolResultIndices.length <= 1) return;
		const latestToolResultIdx = toolResultIndices[toolResultIndices.length - 1];

		let changed = false;
		const nextMessages = event.messages.map((msg, idx) => {
			if (msg.role !== "toolResult" || idx === latestToolResultIdx) return msg;
			const fullText = extractText(msg.content);
			if (fullText.length <= threshold) return msg;

			changed = true;
			const callId = String((msg as { toolCallId?: string }).toolCallId ?? "unknown");
			const toolName = String((msg as { toolName?: string }).toolName ?? "tool");
			const newlyPruned = !prunedCallIds.has(callId);
			prunedCallIds.add(callId);
			if (newlyPruned) {
				pi.appendEntry("custom-state", snapshot());
			}

			const lines = fullText.split(/\r?\n/);
			const firstLine = (lines[0] ?? "").slice(0, 60).replace(/\s+/g, " ").trim();
			const marker =
				`[PRUNED-TOOL-RESULT tool=${toolName} callId=${callId} originalChars=${fullText.length} lines=${lines.length} preview="${firstLine}"]`;

			return {
				...msg,
				content: [{ type: "text" as const, text: marker }],
			};
		});

		if (!changed) return;
		return { messages: nextMessages };
	});

	// 3) Custom deterministic compaction summarizer
	pi.on("session_before_compact", async (event) => {
		const { preparation, branchEntries, customInstructions, reason } = event;
		const allMessages = [...preparation.messagesToSummarize, ...preparation.turnPrefixMessages];
		const serialized = serializeConversation(convertToLlm(allMessages));

		const readFiles = Array.from(preparation.fileOps?.read ?? []).sort();
		const writtenFiles = Array.from(preparation.fileOps?.written ?? []).sort();
		const editedFiles = Array.from(preparation.fileOps?.edited ?? []).sort();
		const customEntriesCount = branchEntries.filter((e) => e.type === "custom" && e.customType === "custom-state").length;

		const summaryLines = [
			"[CUSTOM-COMPACTION-SUMMARY]",
			`Reason: ${reason}`,
			`Instructions: ${customInstructions?.trim() || "(none)"}`,
			`SummarizedMessages: ${allMessages.length}`,
			`PrunedToolCalls: ${prunedCallIds.size}`,
			`CustomStateEntriesOnBranch: ${customEntriesCount}`,
			`ReadFiles: ${readFiles.join(", ") || "(none)"}`,
			`ModifiedFiles: ${[...new Set([...writtenFiles, ...editedFiles])].join(", ") || "(none)"}`,
			"",
			"## Digest",
			serialized.slice(0, 400),
		];

		return {
			compaction: {
				summary: summaryLines.join("\n"),
				firstKeptEntryId: preparation.firstKeptEntryId,
				tokensBefore: preparation.tokensBefore,
				details: {
					summarizer: "seminar-custom-compactor",
					summarizedMessages: allMessages.length,
					prunedToolCalls: prunedCallIds.size,
					customInstructions: customInstructions ?? null,
					readFiles,
				},
			},
		};
	});

	pi.on("session_compact", async (event) => {
		compactionCount += 1;
		lastFromExtension = Boolean(event.fromExtension);
		pi.appendEntry("custom-state", snapshot());
	});
}
