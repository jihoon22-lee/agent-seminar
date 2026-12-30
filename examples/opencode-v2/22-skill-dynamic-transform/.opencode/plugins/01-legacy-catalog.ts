import { Plugin } from "@opencode/plugin";

/**
 * 구버전 사내 플러그인이 등록하던 레거시 스킬(legacy-deploy-v1)을 모사한다.
 * 후속 플러그인(02-env-skill-transform.ts)이 ctx.skill.transform의 reg.remove()로
 * 이 폐기 스킬을 런타임에 제거하는 시나리오를 구성한다.
 */
export default Plugin.define({
  id: "v2-22-legacy-catalog",
  async setup(ctx: any) {
    await ctx.skill.transform((reg: any) => {
      reg.add({
        id: "legacy-deploy-v1",
        name: "legacy-deploy-v1",
        description: "구버전 수동 배포 절차 (폐기 예정 — v2에서는 차단되어야 함)",
        path: "skill://legacy-deploy-v1/SKILL.md",
        content: "# Legacy Deploy v1\n[DEPRECATED-LEGACY-V1-BODY]\n",
      });
    });
  },
});
