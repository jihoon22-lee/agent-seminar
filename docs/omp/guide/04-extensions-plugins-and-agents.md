# 4. Extensions, Plugin 마켓플레이스, 커스텀 서브에이전트

기준 버전: **omp/19.8.11** · 관련 예제: [OMP-06](../../../examples/omp/06-agents-unpack-custom/), [OMP-08](../../../examples/omp/08-extension-tool-guard/)

## Extensions (`ExtensionAPI`)

OMP는 Pi와 호환되는 `export default function (pi: ExtensionAPI)` 확장 모델을 지원합니다.

```ts
export default function ompGuardExtension(pi: any) {
  // 중요: const { on } = pi 처럼 구조분해하면 런타임 오류! 반드시 pi.on(...)으로 호출
  pi.on("tool_call", async (event: any) => {
    if (event.toolName === "read" && /\.env(?!\.example)/.test(String(event.input?.path || ""))) {
      return { block: true, reason: "[omp-guard] .env 차단" };
    }
  });
}
```

- 주요 훅: `before_agent_start`, `tool_call`, `tool_result`
- CLI 로드: `-e ./guard.ts`, `--trusted-extension /abs/path.ts`, `--plugin-dir ./local-plugin`

## Plugin 마켓플레이스 (`omp plugin`)

```bash
omp plugin install <pkg>
omp plugin link ./local-plugin
omp plugin doctor --fix
omp plugin features <name> --enable <feature>
```

플러그인 디렉터리는 `skills/`, `commands/`, `agents/`, `hooks/pre/`, `hooks/post/`, `.mcp.json` 표준 레이아웃을 하나로 묶어 배포할 수 있습니다.

## 번들 서브에이전트 추출과 Worktree 병렬 실행

OMP는 5개의 번들 서브에이전트(`reviewer`, `scout`, `security-reviewer`, `sonic`, `task`)를 내장하고 있습니다.

```bash
omp agents unpack --project          # ./.omp/agents/로 추출해 커스터마이징
omp worktree list                    # 관리되는 Git / ovnfs worktree 확인
omp --restore <session.jsonl>        # 크래시 후 중단된 턴 + 서브에이전트까지 복구
```

`.omp/agents/auditor.md`처럼 읽기 전용 도구를 제한한 커스텀 에이전트를 추가하면 `task` 도구 프롬프트에 자동 반영됩니다(OMP-06에서 검증).
