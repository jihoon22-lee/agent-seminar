export default function trustedAuditExtension(pi: any) {
  pi.on("before_agent_start", async (ev: any) => ({
    systemPrompt: [...ev.systemPrompt, "[TRUSTED-EXT] allowlisted=true"],
  }));

  pi.registerTool({
    name: "trusted_audit_ping",
    label: "Trusted Audit Ping",
    description: "Allowlisted extension loaded via -e or --trusted-extension",
    parameters: pi.typebox.Type.Object({ msg: pi.typebox.Type.String() }),
    async execute(_id: string, params: { msg: string }) {
      return { content: [{ type: "text", text: `TRUSTED-EXT:${params.msg}` }] };
    },
  });
}
