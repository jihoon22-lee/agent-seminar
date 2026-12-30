import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

interface Ticket {
  id: string;
  kind: string;
  priority: string;
  status: string;
  qa_signed: boolean;
  owner: string;
  title: string;
}

interface ReleaseEntry {
  target_date: string;
  tickets: Ticket[];
}

function validateRelease(data: { releases?: Record<string, ReleaseEntry> }, release: string) {
  const rel = data.releases?.[release];
  if (!rel) {
    return {
      release,
      found: false,
      verdict: "NOT_FOUND",
      total: 0,
      blocker_count: 0,
      blockers: [] as Array<Record<string, unknown>>,
      notes: `# Release ${release} — NOT_FOUND\n`,
    };
  }

  const tickets = rel.tickets || [];
  const blockers: Array<{ id: string; priority: string; owner: string; reasons: string[] }> = [];
  for (const t of tickets) {
    const reasons: string[] = [];
    if (t.status !== "done") reasons.push(`status=${t.status}`);
    if (!t.qa_signed) reasons.push("qa_signed=false");
    if (reasons.length > 0) {
      blockers.push({ id: t.id, priority: t.priority, owner: t.owner, reasons });
    }
  }

  const verdict = tickets.length > 0 && blockers.length === 0 ? "READY" : "BLOCKED";
  const lines = [
    `# Release ${release} — ${verdict}`,
    `- Target date: ${rel.target_date || "TBD"}`,
    `- Total tickets: ${tickets.length} (Blockers: ${blockers.length})`,
  ];
  if (blockers.length > 0) {
    lines.push("## Blockers");
    for (const b of blockers) {
      lines.push(`- ${b.id} [${b.priority}] ${b.reasons.join(", ")} (${b.owner})`);
    }
  }
  lines.push("## Changes");
  for (const t of tickets) {
    lines.push(`- [${t.kind}] ${t.id}: ${t.title} (${t.owner})`);
  }

  return {
    release,
    found: true,
    verdict,
    total: tickets.length,
    blocker_count: blockers.length,
    blockers,
    notes: lines.join("\n") + "\n",
  };
}

export default Plugin.define({
  id: "v2-release-validate-tool",
  async setup(ctx) {
    const dataPath = path.join(ctx.location.directory, "tickets.json");

    await ctx.tool.transform((reg: any) => {
      reg.add({
        id: "release_validate",
        name: "release_validate",
        options: { codemode: false },
        description: "릴리스 버전의 티켓 상태(완료 여부·QA 서명)를 검증하고 배포 노트를 생성한다.",
        input: {
          type: "object",
          properties: {
            release: { type: "string", description: "검증할 릴리스 버전 (예: v2.8.0)" },
          },
          required: ["release"],
        },
        output: {
          type: "object",
          properties: {
            release: { type: "string" },
            found: { type: "boolean" },
            verdict: { type: "string" },
            total: { type: "number" },
            blocker_count: { type: "number" },
            notes: { type: "string" },
          },
          required: ["release", "found", "verdict", "notes"],
        },
        async execute(args: { release: string }) {
          const data = JSON.parse(fs.readFileSync(dataPath, "utf-8"));
          const result = validateRelease(data, String(args.release || ""));
          return {
            output: result,
            content: [{ type: "text", text: JSON.stringify(result, null, 2) }],
          };
        },
      });
    });
  },
});
