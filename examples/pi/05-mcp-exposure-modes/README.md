# PI-05: MCP `exposure` 4가지 전략 (`codemode` · `deferred` · `direct` · `hidden`)

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: pi 1.11.0

## 무엇을 보여 주나

Pi의 `mcp.json`은 MCP 도구를 모델 컨텍스트에 얼마나 노출할지 **서버 단위(`exposure`)**와 **도구 패턴 단위(`toolExposure`)**로 정밀 제어합니다.

| 모드 | 동작 | 적합한 경우 |
|---|---|---|
| `codemode` (기본) | 모델에 직접 선언하지 않고 QuickJS `codemode` 스크립트에서만 호출 | 대량 데이터 필터링·병렬 호출 |
| `deferred` | 평소엔 숨겨 두고 `tool_search`로 찾을 때만 다음 턴에 로드 | 도구가 수십 개인 대형 서버 |
| `direct` | 내장 도구처럼 매 턴 직접 선언 (`mcp__<server>__<tool>`) | 자주 쓰는 핵심 도구 1~2개 |
| `hidden` | 연결되어도 모델·스크립트 모두 접근 불가 | `delete_*` 같은 위험 도구 봉인 |

## 따라 하기

```bash
cd examples/pi/05-mcp-exposure-modes
python3 check.py
```
