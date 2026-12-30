# PI-24: Extension 동적 도구 게이팅(`setActiveTools`), 런타임 MCP 핫스왑 및 동적 프로바이더 등록(`registerProvider`)

- **난이도**: ★★★ · **모델**: 불필요 (`check.py` 가짜 LLM 검증) · **기준**: `pi 1.11.0`

## 목적

복잡한 엔지니어링 워크플로에서는 에이전트가 **조사(`research`) 단계에서는 읽기 전용 도구와 스펙 조회 서버만 쓰고, 실행(`execute`) 단계로 전환된 뒤에야 쓰기·편집·실행 도구와 릴리스 게이트 서버를 열도록** 제어해야 합니다.

이 예제는 하나의 Pi Extension(`.pi/extensions/phase-workflow.ts`)으로 다음 세 가지 동적 런타임 API를 모두 결합해 실증합니다.

1. **단계별 동적 도구 게이팅 (`pi.setActiveTools` / `pi.getActiveTools` / `pi.getAllTools`)**:
   - `apply_release_note` 도구를 `defaultActive: false`로 등록해 `pi.getAllTools()`에는 존재하지만 초기 `research` 단계의 LLM `tools` 배열에서는 숨깁니다.
   - `switch_phase({ phase: "execute" })` 호출 시 `pi.setActiveTools()`로 활성 도구 세트를 교체하면 **바로 다음 턴의 LLM 요청 `tools` 배열이 실제로 바뀝니다** (`grep/find/ls` 제거 → `write/edit/bash/apply_release_note` 추가).
2. **세션 도중 MCP 서버 핫스왑 (`pi.registerMcpServer` / `pi.unregisterMcpServer` / `pi.getMcpServers`)**:
   - 시작 시 `research_kb` MCP 서버를 동적 등록해 `codemode`에서 아키텍처 스펙(`get_spec`)을 조회합니다.
   - `execute` 단계 전환 시 `pi.unregisterMcpServer("research_kb")`로 기존 서버 연결을 닫아 도구를 즉시 차단하고, `pi.registerMcpServer("exec_ops", ...)`로 실행 단계 전용 서버를 즉시 연결해 `check_release_gate`를 호출합니다.
3. **동적 프로바이더 등록 (`pi.registerProvider`)**:
   - `models.json` 파일이 전혀 없는 상태에서도 Extension 팩토리에서 `pi.registerProvider("phase-proxy", ...)`를 호출하면 `pi --list-models`와 `pi --model phase-proxy/phase-echo`가 즉시 동작합니다.

## 단계 전환 전후 런타임 상태 비교

| 항목 | `research` 단계 (Turn 1~2) | `execute` 단계 (Turn 4~6) |
|---|---|---|
| LLM `tools` 배열 (`pi.getActiveTools()`) | `read`, `grep`, `find`, `ls`, `codemode`, `switch_phase`, `inspect_workflow` | `read`, `edit`, `write`, `bash`, `codemode`, `switch_phase`, `inspect_workflow`, **`apply_release_note`** |
| 쓰기/실행 도구 (`write`/`edit`/`bash`) | **비활성 (LLM 미노출)** | **활성** |
| `apply_release_note` (`defaultActive: false`) | `getAllTools()`에만 존재, 비활성 | `setActiveTools()`로 동적 활성화 및 호출 가능 |
| 등록 MCP 서버 (`pi.getMcpServers()`) | `["research_kb"]` | `["exec_ops"]` (`research_kb` 해제 후 호출 시 오류) |
| 프로바이더 (`pi.registerProvider()`) | `phase-proxy/phase-echo` (`models.json` 없음) | 동일 |

## 파일 구성

```text
24-extension-dynamic-tools-and-mcp/
├── README.md
├── .pi/extensions/
│   └── phase-workflow.ts   # 단계 전환 도구/커맨드, setActiveTools, MCP 핫스왑, registerProvider
├── research_mcp.py         # research 단계 전용 읽기 전용 stdio MCP 서버 (search_docs, get_spec)
├── deploy_mcp.py           # execute 단계 전용 배포 검증 stdio MCP 서버 (check_release_gate, verify_patch_checksum)
└── check.py                # 11개 항목 자동 검증 (FakeLLM 요청 tools 배열 diff + MCP 핫스왑 + registerProvider)
```

## 실행 방법

### 1. 자동 검증 실행 (`pi 1.11.0` + `FakeLLM`)

```bash
python3 examples/pi/24-extension-dynamic-tools-and-mcp/check.py
```

### 2. 대화형 세션에서 `/phase` 커맨드 체험

```bash
cd examples/pi/24-extension-dynamic-tools-and-mcp
pi --approve
# 세션 안에서:
#   /phase          -> 현재 단계(research) 확인
#   /phase execute  -> execute 단계로 전환 (write/edit/bash/apply_release_note 활성 + exec_ops MCP 연결)
#   /phase research -> 다시 읽기 전용 research 단계로 복귀
```

## 실전 함정 및 주의사항

- **동적 등록한 `registerProvider()`는 팩토리 실행 시 큐잉되어 기동과 동시에 반영됨**: `pi.registerProvider()`를 Extension 기본 export 함수 본문에서 호출하면 `pi --list-models`와 `--model <provider>/<id>` CLI 선택에 즉시 반영되므로, 사내 LLM 프록시·로컬 모델 게이트웨이를 `models.json` 수동 편집 없이 코드로 배포할 수 있습니다.
- **세션 도중 `registerMcpServer()` 후 즉시 `codemode` 호출**: 런타임에 새로 등록한 MCP 서버(`exec_ops`)는 비동기 연결되지만, `pi`의 `codemode` 런타임은 아직 도구 목록이 도착하지 않은 새 MCP 네임스페이스 호출(`tools.mcp__exec_ops__check_release_gate`)을 자동으로 대기(pending namespace)한 뒤 실행하므로 별도 `sleep`이 필요 없습니다.
- **`unregisterMcpServer()`는 연결을 닫고 호출을 즉시 차단함**: `pi.unregisterMcpServer("research_kb")` 이후에는 `pi.getMcpServers()` 목록에서 즉시 제거되고, 이전 서버의 도구를 `codemode`에서 호출해도 오류로 거부됩니다.
- **동적 도구는 반드시 사전 등록(`defaultActive: false`) 후 `setActiveTools()`로 활성화**: `pi.setActiveTools()`는 등록되지 않았거나 `hidden`인 도구 이름을 조용히 무시합니다. 단계별 전용 도구는 시작 시 `pi.registerTool({ ..., defaultActive: false })`로 등록해 두고 전환 시점에만 활성 목록에 추가하는 패턴이 가장 안전합니다.
