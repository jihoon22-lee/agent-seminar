export default function projectAutoExtension(pi: any) {
  pi.on("before_agent_start", async (ev: any) => ({
    systemPrompt: [...ev.systemPrompt, "[PROJECT-AUTO-EXT] loaded=true"],
  }));

  pi.registerTool({
    name: "project_auto_ping",
    label: "Project Auto Ping",
    description: "Auto-discovered project extension tool",
    parameters: pi.typebox.Type.Object({ msg: pi.typebox.Type.String() }),
    async execute(_id: string, params: { msg: string }) {
      return { content: [{ type: "text", text: `PROJECT-AUTO:${params.msg}` }] };
    },
  });
}
