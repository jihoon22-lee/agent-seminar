# PI-10: `--mode rpc` JSONL 제어 + 팀 패키지 종합 워크플로우

- **난이도**: ★★★ · **모델**: 불필요 · **기준**: pi 1.11.0

## 무엇을 보여 주나

1. **`pi --mode rpc`**: stdin으로 JSONL 명령(`get_state`, `get_commands`, `prompt`)을 보내고 stdout으로 구조화된 응답·이벤트를 받는 외부 앱/IDE 통합 프로토콜.
2. **종합 조합**: Extension 가드(PI-07) + MCP Codemode(PI-06) + 팀 프롬프트가 하나의 RPC 세션 안에서 함께 동작하는 것을 확인합니다.

## 따라 하기

```bash
cd examples/pi/10-rpc-and-combined
python3 check.py
```
