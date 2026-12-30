import fs from "node:fs";
import path from "node:path";

// 주의: OMP ExtensionAPI 메서드는 바인딩되지 않은 프로토타입 메서드이므로
// `const { on } = pi`처럼 구조분해하지 말고 반드시 `pi.on(...)` 형태로 호출하세요!
export default function ompGuardExtension(pi: any) {
  const auditPath = path.join(process.cwd(), "logs", "omp-audit.jsonl");
  const record = (entry: Record<string, unknown>) => {
    fs.mkdirSync(path.dirname(auditPath), { recursive: true });
    fs.appendFileSync(auditPath, JSON.stringify(entry) + "\n", "utf-8");
  };

  pi.on("tool_call", async (event: any) => {
    if (event.toolName === "read" && /\.env(?!\.example)/.test(String(event.input?.path || ""))) {
      record({ phase: "blocked", toolName: "read", target: event.input?.path });
      return { block: true, reason: "[omp-guard] .env 파일은 읽을 수 없습니다. .env.example을 사용하세요." };
    }
  });

  pi.on("tool_result", async (event: any) => {
    record({ phase: "executed", toolName: event.toolName, isError: Boolean(event.isError) });
  });
}
