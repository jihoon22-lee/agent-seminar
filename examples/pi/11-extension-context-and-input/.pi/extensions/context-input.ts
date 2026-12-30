import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export default function contextAndInputExtension(pi: ExtensionAPI) {
  // 1. 매 에이전트 턴 시작 직전에 동적 컨텍스트를 systemPrompt에 주입
  pi.on("before_agent_start", async (event) => {
    const envName = process.env.SEMINAR_ENV || "local-dev";
    return {
      systemPrompt: `${event.systemPrompt}\n\n[RUNTIME-CONTEXT] env=${envName} · policy=strict-review`,
    };
  });

  // 2. 사용자 입력을 에이전트 전달 전에 변환 (?quick <질문> -> 3줄 요약 요청으로 확장)
  pi.on("input", async (event) => {
    if (typeof event.text === "string" && event.text.startsWith("?quick ")) {
      const topic = event.text.slice("?quick ".length).trim();
      return {
        action: "transform",
        text: `[QUICK-MODE] 다음 주제를 핵심 3줄로만 답하세요: ${topic}`,
      };
    }
    return { action: "continue" };
  });
}
