export default function acmeProbeTool(pi: any) {
  return {
    name: "acme_probe",
    label: "ACME Probe",
    description: "Custom tool loaded from a --plugin-dir tools/ directory",
    parameters: pi.typebox.Type.Object({
      target: pi.typebox.Type.String({ description: "Environment or service name" }),
    }),
    async execute(_id: string, params: { target: string }) {
      const payload = {
        plugin: "acme-kit",
        tool: "acme_probe",
        target: params.target,
        status: "ok",
      };
      return {
        content: [{ type: "text", text: JSON.stringify(payload) }],
      };
    },
  };
}
