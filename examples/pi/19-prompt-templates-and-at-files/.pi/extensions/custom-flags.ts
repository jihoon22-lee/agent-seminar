/**
 * PI-19: 커스텀 CLI 플래그 등록(`pi.registerFlag`) 및 런타임 조회(`pi.getFlag`)
 *
 * 주의: 확장 팩토리 본문 실행 시점에는 아직 CLI 인자 파싱 전이므로 `getFlag()`가 기본값을 반환합니다.
 * 반드시 `session_start` / `before_agent_start` 등 로딩 완료 이후 이벤트 핸들러에서 조회하세요.
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

export default function customFlagsExtension(pi: ExtensionAPI) {
  pi.registerFlag("profile", {
    description: "실행 프로파일 선택 (standard | release | incident)",
    type: "string",
    default: "standard",
  });

  pi.registerFlag("strict-audit", {
    description: "엄격 감사 모드 활성화 (boolean 플래그 뒤 프롬프트가 오면 -- 또는 =true 사용)",
    type: "boolean",
    default: false,
  });

  // 팩토리 시점의 getFlag()는 항상 기본값을 반환함
  const factoryProfile = String(pi.getFlag("profile"));

  pi.on("before_agent_start", async (event) => {
    const profile = String(pi.getFlag("profile") ?? "standard");
    const strict = Boolean(pi.getFlag("strict-audit"));
    return {
      systemPrompt: `${event.systemPrompt}\n[CUSTOM-FLAGS-PI19] profile=${profile} strict=${strict} factory_seen=${factoryProfile}`,
    };
  });
}
