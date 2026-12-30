# V2-10: 종합 — Policy + Skill + Code Mode MCP + v2 Plugin 장애 분석

- **난이도**: ★★★ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

네 가지 확장 지점이 한 작업에서 역할을 나눠 협력하는 v2 팀 아키텍처의 완성형입니다.

1. **Policy (`opencode.jsonc`)**: `shell` 도구를 전면 차단(`effect: "deny"`).
2. **Skill (`incident-triage`)**: 조회 절차와 보고서 형식을 점진적 공개로 제공.
3. **MCP (`tickets` via Code Mode)**: 외부 장애 티켓 시스템에서 `payment` P1 티켓을 조회.
4. **Plugin (`Plugin.define`)**: `reports/` 바깥 쓰기를 차단하고, Code Mode 내부 MCP 호출까지 포함해 JSONL 감사 로그를 남깁니다.

## 따라 하기

```bash
cd examples/opencode-v2/10-combined-team-platform
python3 check.py
```
