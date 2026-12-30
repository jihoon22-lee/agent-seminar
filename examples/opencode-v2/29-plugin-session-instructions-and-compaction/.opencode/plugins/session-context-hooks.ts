import { Plugin } from "@opencode/plugin";
import fs from "node:fs";
import path from "node:path";

function readTrimmed(filePath: string): string {
  if (!fs.existsSync(filePath)) return "";
  return fs.readFileSync(filePath, "utf-8").trim();
}

export default Plugin.define({
  id: "v2-session-context-hooks",
  async setup(ctx: any) {
    const dir = ctx.location.directory;
    const workspaceFile = path.join(dir, ".opencode", "workspace-context.md");
    const tempAlertFile = path.join(dir, ".opencode", "temp-alert.md");
    const compactionFile = path.join(dir, ".opencode", "compaction-facts.md");
    const logPath = path.join(dir, "logs", "session-hooks.jsonl");

    const writeLog = (entry: Record<string, unknown>) => {
      fs.mkdirSync(path.dirname(logPath), { recursive: true });
      fs.appendFileSync(logPath, JSON.stringify(entry) + "\n", "utf-8");
    };

    let contextTurns = 0;

    // 1. ctx.session.hook("prompt") + ctx.session.instructions.entry (put / remove / list)
    //    사용자 프롬프트 수신 직후, 첫 LLM 요청이 나가기 전에 동적 컨텍스트를 세션에 주입한다.
    //    주입된 항목은 모델 시스템 프롬프트에 <context key="...">...</context> 블록으로 실린다.
    await ctx.session.hook("prompt", async (ev: any) => {
      try {
        const sessionID = ev.sessionID;
        const wsText = readTrimmed(workspaceFile);
        if (wsText) {
          await ctx.session.instructions.entry.put({
            sessionID,
            key: "workspace-brief",
            value: wsText,
          });
        }

        const alertText = readTrimmed(tempAlertFile);
        if (alertText) {
          await ctx.session.instructions.entry.put({
            sessionID,
            key: "temp-alert",
            value: alertText,
          });
        } else {
          await ctx.session.instructions.entry.remove({
            sessionID,
            key: "temp-alert",
          });
        }

        const entries = await ctx.session.instructions.entry.list({ sessionID });
        writeLog({
          kind: "session.prompt",
          sessionID,
          promptText: ev.prompt?.text,
          entryKeys: Array.isArray(entries) ? entries.map((e: any) => e.key) : [],
        });
      } catch (err) {
        writeLog({ kind: "session.prompt.error", error: String(err) });
      }
    });

    // 2. ctx.session.hook("context") — 매 메인 모델 턴 직전 system/messages/options 검사 및 동적 주입
    await ctx.session.hook("context", (ev: any) => {
      try {
        contextTurns += 1;
        const modelID = ev.model?.id || "unknown";
        const agent = ev.agent || "unknown";
        const alertActive = fs.existsSync(tempAlertFile);
        if (Array.isArray(ev.system)) {
          ev.system.push({
            type: "text",
            text: `[CONTEXT-HOOK-V29] turn=${contextTurns} agent=${agent} model=${modelID} alertActive=${alertActive}`,
          });
        }
        writeLog({
          kind: "session.context",
          sessionID: ev.sessionID,
          turn: contextTurns,
          agent,
          modelID,
          alertActive,
          systemCount: Array.isArray(ev.system) ? ev.system.length : 0,
          optionKeys: Object.keys(ev.options || {}),
        });
      } catch (err) {
        writeLog({ kind: "session.context.error", error: String(err) });
      }
    });

    // 3. ctx.session.hook("compaction") — 세션 압축 시 고정 사실을 요약 요청 시스템 프롬프트에 주입
    await ctx.session.hook("compaction", (ev: any) => {
      try {
        const facts = readTrimmed(compactionFile);
        if (facts && Array.isArray(ev.system)) {
          ev.system.push({ type: "text", text: facts });
        }
        writeLog({
          kind: "session.compaction",
          sessionID: ev.sessionID,
          modelID: ev.model?.id || "unknown",
          injectedFacts: Boolean(facts),
          systemCount: Array.isArray(ev.system) ? ev.system.length : 0,
          messageCount: Array.isArray(ev.messages) ? ev.messages.length : 0,
        });
      } catch (err) {
        writeLog({ kind: "session.compaction.error", error: String(err) });
      }
    });

    // 4. ctx.session.hook("title") — 세션 제목 생성 보조 LLM 호출 관찰
    await ctx.session.hook("title", (ev: any) => {
      writeLog({
        kind: "session.title",
        sessionID: ev.sessionID,
        modelID: ev.model?.id || "unknown",
      });
    });

    // 5. ctx.aisdk.hook("sdk" | "language") — 외부 aisdk: 프로바이더 패키지 커스터마이징 훅
    //    (참고: v2.6.7의 내장 @opencode/ai/providers/openai-compatible은 자체 구현을 사용하므로
    //     외부 aisdk: 어댑터 패키지 로딩 시에만 호출된다.)
    await ctx.aisdk.hook("sdk", (ev: any) => {
      writeLog({ kind: "aisdk.sdk", package: ev.package, providerID: ev.model?.providerID });
    });
    await ctx.aisdk.hook("language", (ev: any) => {
      writeLog({ kind: "aisdk.language", providerID: ev.model?.providerID, modelID: ev.model?.id });
    });
    writeLog({ kind: "aisdk.registered", hooks: ["sdk", "language"] });

    // 6. 자동 검증용 옵션: TRIGGER_COMPACT_ON_TOOL=1일 때 첫 도구 실행 시 세션 압축을 1회 트리거
    let triggeredCompact = false;
    await ctx.tool.hook("execute.before", async (ev: any) => {
      if (process.env.TRIGGER_COMPACT_ON_TOOL !== "1" || triggeredCompact) return;
      triggeredCompact = true;
      try {
        const res = await ctx.session.compact({ sessionID: ev.sessionID });
        writeLog({ kind: "session.compact.requested", sessionID: ev.sessionID, compactId: res?.id });
      } catch (err) {
        writeLog({ kind: "session.compact.error", error: String(err) });
      }
    });
  },
});
