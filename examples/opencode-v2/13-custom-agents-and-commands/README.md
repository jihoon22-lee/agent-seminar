# V2-13: 마크다운 기반 커스텀 에이전트(`.opencode/agents/`)와 커스텀 명령(`.opencode/commands/`)

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

1. `.opencode/agents/reviewer.md` 파일 하나에 YAML 프론트매터(`mode: primary`, `permissions` 배열)를 적어 읽기 전용 리뷰 에이전트를 정의합니다.
2. `opencode --standalone debug agents`로 등록된 에이전트와 권한을 확인하고, `opencode run --agent Reviewer` 실행 시 실제로 `shell`과 `write`가 차단되고 `read`만 허용되는지 검증합니다.
3. `.opencode/commands/triage.md`로 `/triage` 슬래시 명령도 마크다운으로 함께 관리하며, v2 파일 감시 덕분에 저장 즉시 핫리로드됩니다.

## 따라 하기

```bash
cd examples/opencode-v2/13-custom-agents-and-commands
opencode --standalone debug agents
python3 check.py
```
