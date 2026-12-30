/**
 * PI-29: Interactive & RPC Extension UI Gate
 *
 * Exercises all core ctx.ui capabilities in both TUI and RPC modes:
 * - Fire-and-forget: setTitle(), setStatus(), setWidget(), notify()
 * - Blocking dialogs: confirm() in tool_call gate, select() in release_deploy tool
 * - Interactive extras: /ui-status command and ctrl+shift+u shortcut
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

const releaseParams = Type.Object({
	service: Type.String({ description: "Target microservice name" }),
	version: Type.String({ description: "Semantic release version" }),
});

export default function (pi: ExtensionAPI) {
	let turnCount = 0;

	pi.on("session_start", async (_event, ctx) => {
		if (!ctx.hasUI) return;
		ctx.ui.setTitle("pi - seminar-paper UI gate");
		ctx.ui.setStatus("seminar-gate", `ready (${ctx.mode})`);
		ctx.ui.setWidget("seminar-gate", [
			"=== Seminar Paper Gate ===",
			`mode=${ctx.mode} | awaiting deployment request`,
		]);
		ctx.ui.notify("seminar-gate loaded", "info");
	});

	pi.on("turn_start", async (_event, ctx) => {
		turnCount += 1;
		if (!ctx.hasUI) return;
		ctx.ui.setStatus("seminar-gate", `turn ${turnCount} running`);
	});

	pi.on("turn_end", async (_event, ctx) => {
		if (!ctx.hasUI) return;
		ctx.ui.setStatus("seminar-gate", `turn ${turnCount} done`);
	});

	// Gate sensitive deployment calls behind ctx.ui.confirm()
	pi.on("tool_call", async (event, ctx) => {
		if (event.toolName !== "release_deploy") return undefined;

		const input = event.input as { service?: string; version?: string };
		const target = `${input.service ?? "unknown"}@${input.version ?? "0.0.0"}`;

		if (!ctx.hasUI) {
			return { block: true, reason: `No UI available to confirm deployment of ${target}` };
		}

		const confirmed = await ctx.ui.confirm(
			"Approve release deployment?",
			`Allow deployment of ${target}?`,
		);

		if (!confirmed) {
			ctx.ui.notify(`Deployment blocked by operator: ${target}`, "warning");
			ctx.ui.setStatus("seminar-gate", "blocked");
			ctx.ui.setWidget("seminar-gate", [
				"=== Seminar Paper Gate ===",
				`BLOCKED ${target}`,
			]);
			return {
				block: true,
				reason: `Operator rejected deployment of ${target}`,
			};
		}

		ctx.ui.notify(`Deployment confirmed: ${target}`, "info");
		ctx.ui.setStatus("seminar-gate", "confirmed");
		return undefined;
	});

	pi.registerTool({
		name: "release_deploy",
		label: "Release Deploy",
		description: "Deploy a microservice release after operator confirm() and environment select() dialogs.",
		promptSnippet: "Deploy a service version after interactive confirm and target environment selection",
		parameters: releaseParams,
		async execute(_toolCallId, params, _signal, _onUpdate, ctx) {
			const env = ctx.hasUI
				? await ctx.ui.select(
						`Select target environment for ${params.service}@${params.version}`,
						["staging", "canary", "production"],
					)
				: "staging";

			if (!env) {
				ctx.ui.notify("Environment selection cancelled", "warning");
				return {
					content: [{ type: "text", text: "Deployment cancelled: no environment selected." }],
					details: { cancelled: true, service: params.service, version: params.version },
					isError: true,
				};
			}

			ctx.ui.setWidget("seminar-gate", [
				"=== Seminar Paper Gate ===",
				`DEPLOYED ${params.service}@${params.version} -> ${env}`,
			]);
			ctx.ui.notify(`Released ${params.service}@${params.version} to ${env}`, "info");

			return {
				content: [
					{
						type: "text",
						text: `RELEASE-OK service=${params.service} version=${params.version} env=${env}`,
					},
				],
				details: { service: params.service, version: params.version, env },
			};
		},
	});

	pi.registerCommand("ui-status", {
		description: "Emit a status refresh and notification via ctx.ui",
		handler: async (_args, ctx) => {
			if (!ctx.hasUI) return;
			ctx.ui.setStatus("seminar-gate", `turns=${turnCount}`);
			ctx.ui.notify(`Seminar gate active (mode=${ctx.mode}, turns=${turnCount})`, "info");
		},
	});

	pi.registerShortcut("ctrl+shift+u", {
		description: "Show Seminar Paper UI Gate status",
		handler: async (ctx) => {
			ctx.ui.notify(`Seminar Paper Gate shortcut triggered (turns=${turnCount})`, "info");
		},
	});
}
