import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

/**
 * OpenCode v2.6.7 ctx.skill.transform(reg) 전체 API(list, get, add, update, remove) 데모:
 * 1. reg.update("opencode", ...)로 내장 skill://opencode 설명에 팀 정책 문구 주입
 * 2. reg.remove("legacy-deploy-v1"), reg.remove("report")로 폐기·비활성 스킬 제거
 * 3. reg.add(...)로 DEPLOY_ENV(staging|production)에 따라 내용이 달라지는 env-runbook 동적 주입
 * 4. 도구 실행 시점(execute.before)에 ctx.skill.list()로 최종 레지스트리(내장 skill:// 포함) 기록
 */
export default Plugin.define({
  id: "v2-22-env-skill-transform",
  async setup(ctx: any) {
    const traceFile = process.env.SKILL_TRACE_FILE;
    const writeTrace = (entry: Record<string, unknown>) => {
      if (!traceFile) return;
      fs.mkdirSync(path.dirname(traceFile), { recursive: true });
      fs.appendFileSync(traceFile, JSON.stringify(entry) + "\n", "utf-8");
    };

    const deployEnv = (process.env.DEPLOY_ENV || "staging").toLowerCase();
    const isProd = deployEnv === "production";

    await ctx.skill.transform((reg: any) => {
      const regMethods = Object.keys(reg).sort();
      const before = reg.list().map((s: any) => ({ id: s.id, path: s.path }));
      const opencodeSkill = reg.get("opencode");

      // 1. 내장 opencode 스킬 설명 보강 (in-place update)
      if (opencodeSkill) {
        reg.update("opencode", (skill: any) => {
          skill.description = `${skill.description} [TEAM-POLICY: V2-ONLY]`;
        });
      }

      // 2. 폐기된 플러그인 스킬 및 불필요한 내장 report 스킬 제거
      reg.remove("legacy-deploy-v1");
      reg.remove("report");

      // 3. 실행 환경(DEPLOY_ENV)에 따라 동적 생성되는 런타임 스킬 주입
      const steps = isProd
        ? [
            "1. 카나리 5% 트래픽 전환 후 오류율 10분 감시",
            "2. 변경 관리 티켓(CHG) 승인자 2인 서명 확인",
            "3. 롤백 스냅샷 ID를 #ops-prod 채널에 고정",
          ]
        : [
            "1. 스테이징 DB 시드 초기화 및 통합 테스트 실행",
            "2. 프리뷰 URL 스모크 체크 통과 확인",
            "3. #ops-staging 채널에 자동 배포 알림 전송",
          ];

      reg.add({
        id: "env-runbook",
        name: "env-runbook",
        description: `${deployEnv} 환경 전용 배포·장애 대응 런북 (런타임 동적 생성). "환경 런북", "배포 절차" 요청에 사용한다.`,
        path: "skill://env-runbook/SKILL.md",
        content: [
          `# ${deployEnv.toUpperCase()} 환경 대응 런북 ([ENV-RUNBOOK:${deployEnv.toUpperCase()}])`,
          "",
          `- 대상 환경: \`${deployEnv}\``,
          `- 승인 요구 수준: ${isProd ? "2인 승인 필수" : "자동 승인 허용"}`,
          "",
          "## 절차",
          ...steps,
        ].join("\n"),
      });

      const after = reg.list().map((s: any) => ({ id: s.id, path: s.path }));
      writeTrace({
        kind: "skill.transform",
        deployEnv,
        regMethods,
        hasBuiltinOpencode: Boolean(opencodeSkill),
        before,
        after,
      });
    });

    // 모든 플러그인과 파일시스템 스킬 로더가 완료된 뒤 최종 ctx.skill.list() 스냅샷 기록
    let loggedRuntime = false;
    await ctx.tool.hook("execute.before", async () => {
      if (loggedRuntime) return;
      loggedRuntime = true;
      const res = await ctx.skill.list();
      const skills = Array.isArray(res?.data) ? res.data : [];
      writeTrace({
        kind: "skill.list.runtime",
        deployEnv,
        skills: skills.map((s: any) => ({ id: s.id, name: s.name, path: s.path })),
      });
    });
  },
});
