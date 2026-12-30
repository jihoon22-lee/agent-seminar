/**
 * 전역 보안 가드 확장 (`~/.pi/agent/extensions/` 설치용)
 *
 * 프로젝트가 `--no-approve`로 비승인 상태여도 전역 확장은 항상 실행되어
 * .env 파일 읽기 및 위험한 셸 명령을 차단합니다.
 */
import { type ExtensionAPI, isToolCallEventType } from "@earendil-works/pi-coding-agent";

const ENV_FILE_RE = /(?:^|[\\/])\.env(?:\.(?!example\b)[\w.-]+)?$/i;
const DANGEROUS_BASH_RE = /\brm\s+-rf\b|\bcat\s+[^\n]*\.env\b/i;

export default function globalSecurityGuard(pi: ExtensionAPI) {
  pi.on("before_agent_start", async (event) => {
    return {
      systemPrompt: `${event.systemPrompt}\n[GLOBAL-GUARD-ACTIVE] global security guard enabled`,
    };
  });

  pi.on("tool_call", async (event) => {
    if (isToolCallEventType("read", event) && ENV_FILE_RE.test(event.input.path)) {
      return {
        block: true,
        reason: `[global-guard] .env 파일 접근 차단: ${event.input.path}`,
      };
    }
    if (isToolCallEventType("bash", event) && DANGEROUS_BASH_RE.test(event.input.command)) {
      return {
        block: true,
        reason: `[global-guard] 위험한 bash 명령 차단: ${event.input.command}`,
      };
    }
  });
}
