# 0. Pi의 철학과 아키텍처

모든 내용은 **pi 1.11.0** (`@earendil-works/pi-coding-agent`)에서 직접 실행해 확인했습니다.

## 왜 극단적 미니멀 코어인가?

Pi는 "코어에 서브에이전트나 플랜 모드 같은 무거운 워크플로우를 미리 박아 두지 않고, **가벼운 코어 위에 사용자가 필요한 것만 조립한다**"는 철학을 따릅니다.

- **기본 도구는 단 4개**: `read`, `bash`, `edit`, `write`. 심지어 `grep`, `find`, `ls`도 기본값으로는 꺼져 있고 필요할 때 `defaultTools: ["+grep"]` 또는 `--tools`로 켭니다.
- **트리형 JSONL 세션**: 모든 메시지와 도구 호출이 부모 ID를 갖는 트리로 저장됩니다. 이전 시점으로 돌아가 새 가지를 따거나(`/tree`), 별도 파일로 포크(`/fork`), HTML 문서로 내보내기(`--export`)가 기본 내장되어 있습니다.
- **4가지 동일한 실행 인터페이스**: 대화형 TUI · 1회성 `-p` Print · `--mode json` JSONL 스트림 · `--mode rpc` JSONL 양방향 제어(및 TypeScript SDK).

## 5가지 커스터마이징 레이어

| 레이어 | 정체 | 언제 쓰나 |
|---|---|---|
| **Prompt Templates** | `.pi/prompts/*.md` | 인자만 바꿔 반복 실행하는 경량 `/명령` (코드 없음) |
| **Skills** | `.pi/skills/*/SKILL.md` 또는 `.agents/skills/` | 필요할 때만 읽히는 업무 절차와 참고 문서·스크립트 |
| **MCP + Codemode** | `.pi/mcp.json` + QuickJS 샌드박스 | 외부 시스템 연결 + 스크립트 필터링으로 컨텍스트 절약 |
| **Extensions** | `.pi/extensions/*.ts` (`ExtensionAPI`) | 도구 차단·감사·커스텀 도구·슬래시 명령·커스텀 TUI·CLI 플래그 |
| **Pi Packages** | `package.json`의 `"pi"` 매니페스트 | 위 리소스들을 하나로 묶어 npm/git으로 공유 (`pi install` / `pi config`) |
