/**
 * PI-25: Built-in `read` Tool Override (Path-Jail + Output Truncation + Audit Header)
 *
 * `pi.registerTool({ name: "read", ... })`는 내장 `read` 도구를 경고 없이 대체합니다.
 * - `renderCall` / `renderResult`를 생략하면 내장 `read` 렌더러(구문 강조 등)가 자동 상속됩니다.
 * - 반면 `promptSnippet` / `promptGuidelines`는 상속되지 않으므로 오버라이드에서 직접 선언합니다.
 */
import { appendFileSync, existsSync, mkdirSync, readdirSync, readFileSync, realpathSync } from "node:fs";
import { dirname, isAbsolute, relative, resolve } from "node:path";
import {
	formatSize,
	truncateHead,
	type ExtensionAPI,
	type TruncationResult,
} from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

const DEFAULT_JAIL_MAX_LINES = 40;
const DEFAULT_JAIL_MAX_BYTES = 4096;

function parsePositiveInt(raw: string | undefined, fallback: number): number {
	if (!raw) return fallback;
	const n = Number.parseInt(raw, 10);
	return Number.isFinite(n) && n > 0 ? n : fallback;
}

function isInsideRoot(root: string, target: string): boolean {
	const rel = relative(root, target);
	return rel === "" || (!rel.startsWith("..") && !isAbsolute(rel));
}

function appendAudit(record: Record<string, unknown>): void {
	const auditPath = process.env.PI_READ_AUDIT_LOG;
	if (!auditPath) return;
	mkdirSync(dirname(auditPath), { recursive: true });
	appendFileSync(auditPath, `${JSON.stringify(record)}\n`, "utf8");
}

interface JailedReadDetails {
	truncation?: TruncationResult;
	jailed: boolean;
	blocked?: boolean;
	reason?: string;
	requestedPath: string;
	resolvedRelativePath?: string;
	totalLines?: number;
}

const readParams = Type.Object({
	path: Type.String({ description: "Workspace-relative (or workspace-contained) path to read" }),
	offset: Type.Optional(Type.Integer({ minimum: 1, description: "1-indexed line number to start reading from" })),
	limit: Type.Optional(Type.Integer({ minimum: 1, description: "Maximum number of lines to read" })),
});

export default function (pi: ExtensionAPI) {
	pi.registerTool({
		name: "read",
		label: "read (jailed+audited)",
		description:
			"Read a file inside the current workspace with path-jail confinement, automatic line/byte truncation, and audit header injection.",
		promptSnippet:
			"Read workspace files safely through the jailed and audited read override (blocks ../ and paths outside cwd)",
		promptGuidelines: [
			"Use read with offset and limit to paginate when the jailed read override reports truncation.",
			"Never attempt to read paths outside the workspace root; read enforces strict path-jail confinement.",
		],
		parameters: readParams,

		async execute(_toolCallId, params, _signal, _onUpdate, ctx) {
			const maxLines = parsePositiveInt(process.env.PI_READ_MAX_LINES, DEFAULT_JAIL_MAX_LINES);
			const maxBytes = parsePositiveInt(process.env.PI_READ_MAX_BYTES, DEFAULT_JAIL_MAX_BYTES);

			const lexicalRoot = resolve(ctx.cwd);
			const canonicalRoot = existsSync(lexicalRoot) ? realpathSync(lexicalRoot) : lexicalRoot;
			const lexicalTarget = resolve(lexicalRoot, params.path);

			// 1) Lexical path-jail check (blocks ../ and outside absolute paths)
			if (!isInsideRoot(lexicalRoot, lexicalTarget)) {
				appendAudit({
					event: "blocked",
					reason: "lexical-escape",
					requestedPath: params.path,
					cwd: lexicalRoot,
					timestamp: new Date().toISOString(),
				});
				return {
					content: [
						{
							type: "text",
							text: `[read-jail] Access denied: "${params.path}" escapes workspace root (${lexicalRoot}). Only files inside the current workspace may be read.`,
						},
					],
					details: {
						jailed: true,
						blocked: true,
						reason: "lexical-escape",
						requestedPath: params.path,
					} satisfies JailedReadDetails,
					isError: true,
				};
			}

			if (!existsSync(lexicalTarget)) {
				return {
					content: [{ type: "text", text: `[read-jail] File not found: "${params.path}"` }],
					details: {
						jailed: true,
						blocked: false,
						reason: "not-found",
						requestedPath: params.path,
					} satisfies JailedReadDetails,
					isError: true,
				};
			}

			// 2) Canonical realpath check (blocks symlink escapes pointing outside cwd)
			const canonicalTarget = realpathSync(lexicalTarget);
			if (!isInsideRoot(canonicalRoot, canonicalTarget)) {
				appendAudit({
					event: "blocked",
					reason: "symlink-escape",
					requestedPath: params.path,
					cwd: canonicalRoot,
					timestamp: new Date().toISOString(),
				});
				return {
					content: [
						{
							type: "text",
							text: `[read-jail] Access denied: "${params.path}" resolves via symlink outside workspace root (${canonicalRoot}).`,
						},
					],
					details: {
						jailed: true,
						blocked: true,
						reason: "symlink-escape",
						requestedPath: params.path,
					} satisfies JailedReadDetails,
					isError: true,
				};
			}

			// 3) Read content, slice offset/limit, and apply Pi's truncateHead()
			const raw = readFileSync(canonicalTarget, "utf8");
			const allLines = raw.split(/\r?\n/);
			const startIdx = params.offset ? Math.max(0, params.offset - 1) : 0;
			const endIdx = params.limit ? Math.min(allLines.length, startIdx + params.limit) : allLines.length;
			const selectedText = allLines.slice(startIdx, endIdx).join("\n");

			const truncation = truncateHead(selectedText, { maxLines, maxBytes });
			const relPath = relative(canonicalRoot, canonicalTarget).replace(/\\/g, "/") || ".";
			const shownStart = allLines.length === 0 ? 0 : startIdx + 1;
			const shownEnd = startIdx + truncation.outputLines;

			// 4) Audit header injection
			const auditHeader = `[AUDIT-READ path=${relPath} lines=${shownStart}-${shownEnd}/${allLines.length} bytes=${truncation.outputBytes} truncated=${truncation.truncated}]`;
			let text = `${auditHeader}\n${truncation.content}`;

			if (truncation.truncated) {
				const nextOffset = shownEnd + 1;
				text += `\n\n[Output truncated: showing ${truncation.outputLines} of ${truncation.totalLines} selected lines (${formatSize(truncation.outputBytes)} of ${formatSize(truncation.totalBytes)}). Limits: ${maxLines} lines / ${formatSize(maxBytes)}. Continue with read(path="${relPath}", offset=${nextOffset}, limit=${maxLines})]`;
			}

			appendAudit({
				event: "allowed",
				requestedPath: params.path,
				relPath,
				shownStart,
				shownEnd,
				totalLines: allLines.length,
				truncated: truncation.truncated,
				timestamp: new Date().toISOString(),
			});

			return {
				content: [{ type: "text", text }],
				details: {
					truncation: truncation.truncated ? truncation : undefined,
					jailed: true,
					blocked: false,
					requestedPath: params.path,
					resolvedRelativePath: relPath,
					totalLines: allLines.length,
				} satisfies JailedReadDetails,
			};
		},
	});

	// Extension-only custom tool to demonstrate `--no-builtin-tools` vs `--no-tools`
	pi.registerTool({
		name: "workspace_info",
		label: "Workspace Info",
		description: "Inspect the jailed workspace root, fixture entries, and active read-override limits.",
		promptSnippet: "Return jailed workspace metadata and active line/byte truncation caps",
		parameters: Type.Object({}),
		async execute(_toolCallId, _params, _signal, _onUpdate, ctx) {
			const maxLines = parsePositiveInt(process.env.PI_READ_MAX_LINES, DEFAULT_JAIL_MAX_LINES);
			const maxBytes = parsePositiveInt(process.env.PI_READ_MAX_BYTES, DEFAULT_JAIL_MAX_BYTES);
			const entries = readdirSync(ctx.cwd).sort();
			const info = {
				cwd: ctx.cwd,
				entries,
				readLimits: { maxLines, maxBytes },
			};
			return {
				content: [{ type: "text", text: JSON.stringify(info, null, 2) }],
				details: info,
			};
		},
	});
}
