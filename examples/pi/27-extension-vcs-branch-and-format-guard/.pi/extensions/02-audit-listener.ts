/**
 * PI-27 (Extension 2/2): Cross-Extension Audit Listener (`pi.events`)
 *
 * `01-branch-and-format.ts`가 `pi.events.emit("guard:event", ...)`로 발행한 이벤트를
 * 독립된 확장 파일에서 수신해 `PI_AUDIT_LOG` 경로에 구조화된 JSONL 감사 로그로 영속 기록합니다.
 */
import { appendFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export default function (pi: ExtensionAPI) {
	let seq = 0;
	let fallbackCwd = process.cwd();

	pi.on("session_start", (_event, ctx) => {
		fallbackCwd = ctx.cwd;
	});

	pi.events.on("guard:event", (payload: unknown) => {
		const logPath = process.env.PI_AUDIT_LOG || join(fallbackCwd, "logs", "vcs-guard-audit.jsonl");
		seq += 1;
		const base = typeof payload === "object" && payload !== null ? (payload as Record<string, unknown>) : { value: payload };
		const record = {
			seq,
			listener: "02-audit-listener",
			receivedAt: new Date().toISOString(),
			...base,
		};
		mkdirSync(dirname(logPath), { recursive: true });
		appendFileSync(logPath, `${JSON.stringify(record)}\n`, "utf8");
	});
}
