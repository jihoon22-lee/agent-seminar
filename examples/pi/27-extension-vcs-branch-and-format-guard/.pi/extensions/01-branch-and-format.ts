/**
 * PI-27 (Extension 1/2): Git Branch Protection + Post-Write Python/JSON Syntax Guard
 *
 * - `tool_call`에서 `pi.exec("git", ["rev-parse", "--abbrev-ref", "HEAD"])`로 현재 브랜치를 확인해
 *   보호 브랜치(기본 main, master)에 대한 write/edit를 차단합니다.
 * - `tool_result`에서 수정된 `.py`/`.json` 파일의 문법을 검증하고 구조화된 피드백을 모델 결과에 덧붙입니다.
 * - 모든 판단 이벤트는 `pi.events.emit("guard:event", ...)`로 발행해 `02-audit-listener.ts`로 전달합니다.
 */
import { existsSync, readFileSync } from "node:fs";
import { extname, resolve } from "node:path";
import { isToolCallEventType, type ExtensionAPI } from "@earendil-works/pi-coding-agent";

function getProtectedBranches(): Set<string> {
	const raw = process.env.PI_PROTECTED_BRANCHES || "main,master";
	return new Set(
		raw
			.split(",")
			.map((b) => b.trim())
			.filter(Boolean),
	);
}

export default function (pi: ExtensionAPI) {
	// 1) Branch guard before write / edit executes
	pi.on("tool_call", async (event, ctx) => {
		if (!isToolCallEventType("write", event) && !isToolCallEventType("edit", event)) {
			return undefined;
		}

		const targetPath = event.input.path;
		const gitRes = await pi.exec("git", ["rev-parse", "--abbrev-ref", "HEAD"], {
			cwd: ctx.cwd,
			timeout: 5000,
		});

		if (gitRes.code !== 0) {
			// Not inside a git worktree: allow but record event
			pi.events.emit("guard:event", {
				kind: "branch_unknown",
				tool: event.toolName,
				path: targetPath,
				branch: null,
				timestamp: new Date().toISOString(),
			});
			return undefined;
		}

		const branch = gitRes.stdout.trim();
		const protectedBranches = getProtectedBranches();

		if (protectedBranches.has(branch)) {
			pi.events.emit("guard:event", {
				kind: "branch_blocked",
				tool: event.toolName,
				path: targetPath,
				branch,
				timestamp: new Date().toISOString(),
			});
			return {
				block: true,
				reason: `[vcs-guard] Protected branch "${branch}" blocks direct ${event.toolName} to "${targetPath}". Create or checkout a feature/* branch before editing files.`,
			};
		}

		pi.events.emit("guard:event", {
			kind: "branch_allowed",
			tool: event.toolName,
			path: targetPath,
			branch,
			timestamp: new Date().toISOString(),
		});
		return undefined;
	});

	// 2) Post-write / post-edit syntax & format validation
	pi.on("tool_result", async (event, ctx) => {
		if ((event.toolName !== "write" && event.toolName !== "edit") || event.isError) {
			return undefined;
		}

		const rawPath = typeof (event.input as { path?: unknown })?.path === "string"
			? (event.input as { path: string }).path
			: undefined;
		if (!rawPath) return undefined;

		const absPath = resolve(ctx.cwd, rawPath);
		if (!existsSync(absPath)) return undefined;

		const ext = extname(absPath).toLowerCase();
		let feedback: string | undefined;
		let lintStatus: "ok" | "error" | undefined;

		if (ext === ".py") {
			// Use ast.parse so no __pycache__/*.pyc files are generated inside the workspace
			const checkRes = await pi.exec(
				"python3",
				[
					"-c",
					"import ast, sys; ast.parse(open(sys.argv[1], encoding='utf-8').read(), filename=sys.argv[1])",
					absPath,
				],
				{ cwd: ctx.cwd, timeout: 5000, signal: ctx.signal },
			);
			if (checkRes.code !== 0) {
				const errText = (checkRes.stderr || checkRes.stdout || "Python syntax error").trim();
				lintStatus = "error";
				feedback = `\n[FORMAT-GUARD:ERROR] Python syntax check failed for ${rawPath}:\n${errText}`;
				pi.events.emit("guard:event", {
					kind: "lint_error",
					language: "python",
					tool: event.toolName,
					path: rawPath,
					error: errText.slice(0, 300),
					timestamp: new Date().toISOString(),
				});
			} else {
				lintStatus = "ok";
				feedback = `\n[FORMAT-GUARD:OK] Python syntax check passed for ${rawPath}.`;
				pi.events.emit("guard:event", {
					kind: "lint_ok",
					language: "python",
					tool: event.toolName,
					path: rawPath,
					timestamp: new Date().toISOString(),
				});
			}
		} else if (ext === ".json") {
			try {
				JSON.parse(readFileSync(absPath, "utf8"));
				lintStatus = "ok";
				feedback = `\n[FORMAT-GUARD:OK] JSON validation passed for ${rawPath}.`;
				pi.events.emit("guard:event", {
					kind: "lint_ok",
					language: "json",
					tool: event.toolName,
					path: rawPath,
					timestamp: new Date().toISOString(),
				});
			} catch (err) {
				const errText = err instanceof Error ? err.message : String(err);
				lintStatus = "error";
				feedback = `\n[FORMAT-GUARD:ERROR] JSON validation failed for ${rawPath}: ${errText}`;
				pi.events.emit("guard:event", {
					kind: "lint_error",
					language: "json",
					tool: event.toolName,
					path: rawPath,
					error: errText.slice(0, 300),
					timestamp: new Date().toISOString(),
				});
			}
		}

		if (!feedback) return undefined;

		return {
			content: [...event.content, { type: "text" as const, text: feedback }],
			details: {
				...(typeof event.details === "object" && event.details !== null ? event.details : {}),
				formatGuard: { status: lintStatus, path: rawPath },
			},
		};
	});
}
