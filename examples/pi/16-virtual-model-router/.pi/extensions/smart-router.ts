/**
 * PI-16: Virtual Model Router (`router/smart` & `router/phased`)
 *
 * - `router/smart`: 프롬프트 의도(경량 vs 아키텍처/보안/설계)와 가상 thinking level(`low`/`high`)에 따라
 *   `fake/fast`와 `fake/deep`으로 동적 라우팅하며, 도구 후속 요청(`continuation`)은 직전 물리 모델에 고정(sticky)해
 *   프롬프트 캐시 미스를 방지합니다.
 * - `router/phased`: 세션 브랜치에 저장되는 `request.state`를 활용해 `planning(fake/deep)` 단계에서
 *   첫 `write`/`edit` 성공 직후 `implementation(fake/fast)` 단계로 전환하고, 세션 재개(`--continue`) 후에도 유지합니다.
 */
import type { Message } from "@earendil-works/pi-ai";
import type {
  ExtensionAPI,
  ExtensionContext,
  ModelRoute,
  ModelRouteRequest,
} from "@earendil-works/pi-coding-agent";

const TARGET_PROVIDER = "fake";
const FAST_ID = "fast";
const DEEP_ID = "deep";

const DEEP_INTENT_RE =
  /\b(architecture|design|refactor|security|migration|rfc|adr|threat\s*model)\b|아키텍처|설계|리팩토링|보안|마이그레이션|장애\s*근본/i;

const EDIT_TOOLS = new Set(["edit", "write"]);

interface SmartState {
  tier: "fast" | "deep";
  reason: "intent-fast" | "intent-deep" | "thinking-high" | "thinking-low";
  turns: number;
}

interface PhasedState {
  phase: "planning" | "implementation";
  switches: number;
}

function lastUserText(messages: readonly Message[]): string {
  const userMsg = messages.filter((m) => m.role === "user").at(-1);
  if (!userMsg) return "";
  if (typeof userMsg.content === "string") return userMsg.content;
  return userMsg.content
    .flatMap((block) => (block.type === "text" ? [block.text] : []))
    .join("\n");
}

function editedSinceLastUser(messages: readonly Message[]): boolean {
  const lastUserIdx = messages.findLastIndex((m) => m.role === "user");
  return messages
    .slice(lastUserIdx + 1)
    .some((m) => m.role === "toolResult" && EDIT_TOOLS.has(m.toolName) && !m.isError);
}

function resolvePhysical(ctx: ExtensionContext, id: string) {
  const model = ctx.modelRegistry.find(TARGET_PROVIDER, id);
  if (!model) {
    throw new Error(`[virtual-router] 물리 모델 ${TARGET_PROVIDER}/${id}를 models.json에서 찾을 수 없습니다.`);
  }
  return model;
}

export default function virtualModelRouterExtension(pi: ExtensionAPI) {
  // 1) 의도 + thinkingLevel 기반 라우터 + sticky continuation
  pi.registerVirtualModel<SmartState>({
    provider: "router",
    id: "smart",
    name: "Smart Intent Router (fast/deep)",
    // 주의: Pi 기본 defaultThinkingLevel은 "medium"이므로,
    // "medium"을 포함해야 기본 선택 시 의도 기반 분기로 동작합니다(누락 시 "high"로 클램핑됨).
    thinkingLevels: ["low", "medium", "high"],
    contextWindow: 128_000,
    maxTokens: 8_192,
    route(request: ModelRouteRequest<SmartState>, ctx: ExtensionContext): ModelRoute<SmartState> {
      if (request.reason === "direct") {
        return { model: resolvePhysical(ctx, FAST_ID), thinkingLevel: "off" };
      }

      // 도구 후속 호출(continuation)이나 재시도(retry)는 직전 물리 모델에 고정해 프롬프트 캐시 유지
      const sticky = request.failed ?? request.previous;
      if (request.reason !== "user" && sticky) {
        return {
          model: sticky.model,
          thinkingLevel: sticky.thinkingLevel ?? "off",
          state: request.state,
        };
      }

      const prevTurns = request.state?.turns ?? 0;
      const promptText = lastUserText(request.messages);

      let tier: "fast" | "deep" = "fast";
      let reason: SmartState["reason"] = "intent-fast";

      if (request.thinkingLevel === "high") {
        tier = "deep";
        reason = "thinking-high";
      } else if (request.thinkingLevel === "low") {
        tier = "fast";
        reason = "thinking-low";
      } else if (DEEP_INTENT_RE.test(promptText)) {
        tier = "deep";
        reason = "intent-deep";
      }

      const model = resolvePhysical(ctx, tier === "deep" ? DEEP_ID : FAST_ID);
      return {
        model,
        thinkingLevel: "off",
        state: { tier, reason, turns: prevTurns + 1 },
      };
    },
  });

  // 2) 상태 기반 단계 전환 라우터 (planning: deep -> 첫 write/edit 성공 후 implementation: fast)
  pi.registerVirtualModel<PhasedState>({
    provider: "router",
    id: "phased",
    name: "Phased Plan-to-Build Router",
    thinkingLevels: ["low", "high"],
    contextWindow: 128_000,
    maxTokens: 8_192,
    route(request: ModelRouteRequest<PhasedState>, ctx: ExtensionContext): ModelRoute<PhasedState> {
      if (request.reason === "direct") {
        return { model: resolvePhysical(ctx, FAST_ID), thinkingLevel: "off" };
      }

      const state = request.state;
      if (!state) {
        return {
          model: resolvePhysical(ctx, DEEP_ID),
          thinkingLevel: "off",
          state: { phase: "planning", switches: 0 },
        };
      }

      if (state.phase === "planning" && editedSinceLastUser(request.messages)) {
        return {
          model: resolvePhysical(ctx, FAST_ID),
          thinkingLevel: "off",
          state: { phase: "implementation", switches: state.switches + 1 },
        };
      }

      const targetId = state.phase === "planning" ? DEEP_ID : FAST_ID;
      return {
        model: resolvePhysical(ctx, targetId),
        thinkingLevel: "off",
        state,
      };
    },
  });
}
