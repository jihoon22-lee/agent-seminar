import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";

const OWNERS: Record<string, { team: string; oncall: string }> = {
  payment: { team: "결제 플랫폼팀", oncall: "@kim-pay" },
  auth: { team: "인증 보안팀", oncall: "@lee-auth" },
};

export default function teamToolsExtension(pi: ExtensionAPI) {
  // 1. TypeBox 스키마 기반 커스텀 도구 등록
  pi.registerTool({
    name: "service_owner",
    label: "Service Owner",
    description: "사내 서비스의 담당 팀과 현재 온콜 담당자를 조회한다.",
    parameters: Type.Object({
      service: Type.String({ description: "서비스 이름 (예: payment, auth)" }),
    }),
    async execute(_toolCallId, params) {
      const info = OWNERS[params.service.toLowerCase()];
      if (!info) {
        return {
          content: [{ type: "text", text: `알 수 없는 서비스: ${params.service}` }],
          details: { found: false },
          isError: true,
        };
      }
      // 세션 트리에 커스텀 엔트리 영속화
      pi.appendEntry("owner_lookup", { service: params.service, ...info });
      return {
        content: [{ type: "text", text: `${params.service} → ${info.team} (온콜: ${info.oncall})` }],
        details: { found: true, ...info },
      };
    },
  });

  // 2. 커스텀 슬래시 명령 등록
  pi.registerCommand("owners", {
    description: "등록된 서비스 담당 팀 목록 표시",
    handler: async (_args, ctx) => {
      ctx.ui.notify(Object.keys(OWNERS).join(", "), "info");
    },
  });
}
