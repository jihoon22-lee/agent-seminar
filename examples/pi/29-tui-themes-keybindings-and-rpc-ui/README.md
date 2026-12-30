# PI-29: 커스텀 TUI 테마(`seminar-paper`) · 단축키(`keybindings.json`) & RPC Extension UI 왕복 프로토콜

- **난이도**: ★★★ · **모델**: 불필요 (`FakeLLM` + 양방향 RPC 클라이언트 자동 검증) · **기준**: `pi 1.11.0`

## 목적

Pi의 터미널 외형·조작 커스터마이징과 **헤드리스/IDE/외부 UI 통합용 RPC Extension UI 서브프로토콜**을 한 번에 익히는 예제입니다.

1. **커스텀 테마 (`.pi/themes/seminar-paper.json`)**:
   - Pi 내장 테마(`light.json`)와 동일한 58개 색상 토큰과 OKHSL 변수를 엄격한 JSON Schema 규칙(추가 키 불허)에 맞춰 구성한 따뜻한 종이 톤 라이트 테마입니다.
2. **커스텀 키바인딩 (`keybindings.json`)**:
   - `<agent-dir>/keybindings.json` 형식으로 `app.session.*`, `app.tools.expand`, `tui.altScreen.*` 단축키를 재지정하고, 빈 배열(`[]`)로 특정 기본 단축키를 비활성화하는 패턴을 보여줍니다.
3. **RPC Extension UI 왕복 (`.pi/extensions/rpc-ui-gate.ts`)**:
   - `ctx.ui.setStatus()`, `ctx.ui.setWidget()`, `ctx.ui.notify()`(fire-and-forget)와 `ctx.ui.confirm()`, `ctx.ui.select()`(블로킹 다이얼로그)를 모두 사용합니다.
   - RPC 모드(`pi --mode rpc`)에서는 이 호출들이 stdout의 `extension_ui_request` JSONL 프레임으로 변환되며, 클라이언트가 stdin으로 `extension_ui_response`를 돌려주면 확장 코드의 `await`가 즉시 재개됩니다.

## `pi 1.11.0` 테마 CLI 플래그 주의사항

`pi 1.11.0`에서는 테마 **로드**와 **선택** 플래그가 구분되어 있습니다.

| 플래그 | 역할 | 예시 |
|---|---|---|
| `--theme <path>` | 테마 JSON 파일 또는 디렉터리를 로드 (반복 가능) | `--theme .pi/themes/seminar-paper.json` |
| `--use-theme <name[/name]>` | 시작 시 활성화할 테마 이름을 선택 | `--use-theme seminar-paper` |

> 프로젝트 내부 `.pi/themes/seminar-paper.json`은 `--approve`로 자동 발견되므로 `--use-theme seminar-paper`만으로도 선택할 수 있으며, 명시적으로 함께 지정할 때는 `--theme .pi/themes/seminar-paper.json --use-theme seminar-paper`를 사용합니다. 또한 RPC 모드에서는 `ctx.ui.getTheme()`/`setTheme()`이 의도적으로 비활성(no-op)이며, 테마 JSON Schema 엄격 검증은 대화형 TUI 시작 시 수행됩니다.

## RPC Extension UI 왕복 흐름

```
Client (check.py)                                   Pi (--mode rpc + rpc-ui-gate.ts)
  │                                                   │
  ├── prompt ("billing 2.1.0 배포") ──────────────────►│ tool_call(release_deploy)
  │◄── extension_ui_request {method:"confirm", id} ───┤   await ctx.ui.confirm(...)
  ├── extension_ui_response {id, confirmed: false} ──►│   -> { block: true } (select 미실행)
  │◄── extension_ui_request {method:"notify", warn} ──┤
  │◄── agent_settled ─────────────────────────────────┤
  │                                                   │
  ├── prompt ("다시 배포") ───────────────────────────►│ tool_call(release_deploy)
  │◄── extension_ui_request {method:"confirm", id} ───┤   await ctx.ui.confirm(...)
  ├── extension_ui_response {id, confirmed: true} ───►│   -> execute() 진입
  │◄── extension_ui_request {method:"select", opts} ──┤   await ctx.ui.select(...)
  ├── extension_ui_response {id, value: "canary"} ───►│   -> DEPLOYED billing@2.1.0 -> canary
  │◄── extension_ui_request {method:"setWidget"} ─────┤
  │◄── agent_settled ─────────────────────────────────┤
```

## 파일 구성

```
29-tui-themes-keybindings-and-rpc-ui/
├── README.md
├── check.py                                # 스키마·PTY 테마 검증 + 양방향 RPC UI 11개 항목 검증
├── keybindings.json                        # <agent-dir>/keybindings.json 샘플 설정
└── .pi/
    ├── themes/
    │   └── seminar-paper.json              # 58개 토큰 완비 커스텀 OKHSL 테마
    └── extensions/
        └── rpc-ui-gate.ts                  # confirm/select/setStatus/setWidget/notify 게이트 확장
```

## 실행 방법

```bash
cd examples/pi/29-tui-themes-keybindings-and-rpc-ui

# 자동 검증 실행 (테마 스키마·PTY 엄격 검증·RPC Extension UI 양방향 왕복)
python3 check.py

# 대화형 TUI에서 커스텀 테마로 직접 실행해 보기
pi --approve --theme .pi/themes/seminar-paper.json --use-theme seminar-paper
```

## 기대 결과

`python3 check.py` 실행 시 아래 11개 항목이 모두 `[PASS]`로 통과합니다.

- `seminar-paper.json`이 내장 `light.json`의 58개 색상 토큰과 정확히 일치하고, 대화형 PTY 부팅에서 스키마 오류·폴백 없이 로드됨
- 음수 검증: 스키마에 없는 토큰(`unknownToken`)이 들어간 테마는 `must not have additional properties` 오류와 함께 `system` 테마로 폴백됨
- `pi --mode rpc` 실행에서 `confirm`, `select`, `setStatus`, `setWidget`, `notify` 5종 `extension_ui_request` 프레임이 모두 출력됨
- Turn 1(`confirmed: false`): `tool_call`에서 배포가 차단되고 `select`는 호출되지 않으며 경고 `notify`와 거부 오류가 모델에 전달됨
- Turn 2(`confirmed: true`, `value: "canary"`): `release_deploy`가 실행되어 `DEPLOYED billing@2.1.0 -> canary` 위젯 업데이트와 `RELEASE-OK` 결과를 반환함
