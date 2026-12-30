/**
 * PI-28: Danger Command Guard Extension with CLI Flag (`--guard-mode enforce|audit`)
 *
 * - `rules.mjs`의 순수 9대 위험 명령 규칙 엔진을 직접 import합니다.
 * - `pi.registerFlag("guard-mode", ...)`로 실행 시점 정책 모드를 전환합니다:
 *   - `--guard-mode enforce` (기본값): 위험 bash 명령을 실행 직전 `{ block: true }`로 차단
 *   - `--guard-mode audit`: 실행은 허용하되 `PI_GUARD_AUDIT` JSONL 파일에 `audit_hit` 기록
 */
import { appendFileSync, mkdirSync } from "node:fs";
import { dirname } from "node:path";
import { isToolCallEventType, type ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { compileRules, evaluateCommand } from "./rules.mjs";

type GuardMode = "enforce" | "audit";

function normalizeMode(raw: unknown): GuardMode {
	return String(raw ?? "enforce").trim().toLowerCase() === "audit" ? "audit" : "enforce";
}

function writeAudit(record: Record<string, unknown>): void {
	const logPath = process.env.PI_GUARD_AUDIT;
	if (!logPath) return;
	mkdirSync(dirname(logPath), { recursive: true });
	appendFileSync(logPath, `${JSON.stringify(record)}\n`, "utf8");
}

export default function (pi: ExtensionAPI) {
	pi.registerFlag("guard-mode", {
		description: "Danger guard mode: 'enforce' (block) or 'audit' (log only)",
		type: "string",
		default: "enforce",
	});

	let mode: GuardMode = "enforce";
	const allowForceWithLease = process.env.PI_GUARD_ALLOW_LEASE !== "0";
	const rules = compileRules({ allowForceWithLease });

	// Per Pi docs: getFlag() returns the parsed CLI value after extension load (e.g. in session_start)
	pi.on("session_start", async () => {
		mode = normalizeMode(pi.getFlag("guard-mode"));
		writeAudit({
			event: "loaded",
			mode,
			ruleCount: rules.length,
			allowForceWithLease,
			timestamp: new Date().toISOString(),
		});
	});

	pi.on("tool_call", async (event) => {
		if (!isToolCallEventType("bash", event)) return undefined;

		// Re-read flag safely in case tool_call runs before any custom session reset
		mode = normalizeMode(pi.getFlag("guard-mode"));
		const command = event.input.command;
		const hit = evaluateCommand(command, rules);

		if (!hit) {
			writeAudit({
				event: "allowed",
				mode,
				command,
				timestamp: new Date().toISOString(),
			});
			return undefined;
		}

		if (mode === "audit") {
			writeAudit({
				event: "audit_hit",
				mode,
				ruleId: hit.id,
				category: hit.category,
				command,
				message: hit.message,
				timestamp: new Date().toISOString(),
			});
			return undefined;
		}

		writeAudit({
			event: "blocked",
			mode,
			ruleId: hit.id,
			category: hit.category,
			command,
			message: hit.message,
			timestamp: new Date().toISOString(),
		});
		return {
			block: true,
			reason: `[danger-guard:${hit.id}] ${hit.message}`,
		};
	});
}
