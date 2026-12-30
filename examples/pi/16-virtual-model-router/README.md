# PI-16: 가상 모델 라우터 (`pi.registerVirtualModel`) — 의도·Thinking·상태 기반 동적 라우팅

- **난이도**: ★★★ · **모델**: 불필요(자동 검증은 `FakeLLM`으로 `body["model"]` 실측) · **기준**: pi `1.11.0`

## 목적

실무에서는 모든 턴에 최고가 모델을 쓰면 비용과 지연이 폭증하고, 모든 턴에 경량 모델을 쓰면 설계·보안 작업 품질이 떨어집니다. Pi의 **Virtual Model(`pi.registerVirtualModel`)**은 사용자가 단일 모델(`--model router/smart`)만 선택해도 매 요청 직전에 `route(request, ctx)` 콜백이 물리 모델과 thinking level을 결정해 디스패치하는 공식 확장 API입니다.

이 예제는 실제 `pi 1.11.0`과 로컬 `FakeLLM`의 HTTP 요청 본문(`body["model"]`)을 검사해 다음 패턴을 검증합니다.

1. **의도 기반 라우팅 (`router/smart`)**: 일반/경량 프롬프트는 `fake/fast`, 아키텍처·보안·설계·마이그레이션 프롬프트는 `fake/deep`으로 라우팅
2. **가상 Thinking Level 입력 활용 (`router/smart:high`)**: 사용자가 `:high`를 명시하면 경량 문장도 `fake/deep`으로 승격
3. **Sticky Continuation (프롬프트 캐시 보존)**: 턴 도중 도구 호출 후속 요청(`request.reason === "continuation"`)은 직전 물리 모델(`request.previous`)을 유지
4. **Selection vs Dispatch 분리 기록**: 세션 JSONL의 `model_change`에는 가상 선택(`router/smart`), 각 assistant 메시지에는 실제 물리 모델(`fake/deep` 또는 `fake/fast`)이 분리 기록됨
5. **세션 브랜치 상태 전환 (`router/phased`)**: Pi 공식 `jev-router.ts` 패턴처럼 `planning(deep)`에서 첫 `write`/`edit` 성공 직후 `request.state`를 `implementation(fast)`으로 전환하고, 동일 세션 재개 후에도 상태를 유지
6. **실패 안전성(Fail-Closed)**: 대상 물리 모델이 `models.json`에 없으면 조용히 다른 모델로 보내지 않고 오류로 종료

## 파일 구성

```text
16-virtual-model-router/
├── README.md                              이 문서
├── check.py                               가상 모델 등록·fast/deep 라우팅·sticky·세션 상태·오류 처리 9항목 검증
├── models.example.json                    fake/fast + fake/deep 2계층 models.json 구성 예시
├── sample-service.ts                      sticky continuation 도구 호출(read) 대상 샘플 파일
└── .pi/
    └── extensions/
        └── smart-router.ts                router/smart 및 router/phased 가상 모델 등록 확장
```

## 검증 명령

### 1. 자동 검증 실행 (권장, 모델 불필요)

```bash
python3 examples/pi/16-virtual-model-router/check.py
# 또는 통합 러너:
python3 tools/run_checks.py 16-virtual-model-router
```

### 2. CLI로 등록된 가상 모델 목록 확인

```bash
cd examples/pi/16-virtual-model-router
pi --approve --list-models router
```

## 핵심 포인트

### Virtual Model 선택(Selection)과 디스패치(Dispatch)의 분리

| 구분 | 기록 위치 | 예시 값 |
|---|---|---|
| **Selection (가상 선택)** | 세션 JSONL `model_change`, `ctx.model`, `--model` | `router/smart`, `thinkingLevel: "high"` |
| **Dispatch (물리 실행)** | 각 assistant 메시지(`provider`, `model`), 실제 HTTP 요청 `body["model"]` | `fake/deep` 또는 `fake/fast` |

### `request.reason`별 권장 라우팅 전략

| `request.reason` | 발생 시점 | 권장 처리 |
|---|---|---|
| `user` | 사용자 새 메시지(steering·follow-up 포함) | 의도 분류·thinkingLevel·단계(`request.state`)로 물리 모델 선택 |
| `continuation` | 도구 결과 수신 후 에이전트 루프 후속 턴 | `request.previous` 유지(캐시 보존) 또는 1회성 phase 전환(`router/phased`) |
| `retry` | 실패 후 자동 재시도(컨텍스트 초과 컴팩션 후 포함) | `request.failed` 유지 또는 과부하/오류 시 대체 모델로 전환 |
| `direct` | 컴팩션 요약 등 에이전트 루프 외부 호출 | 경량 모델(`fake/fast`) 고정 (`direct`에서 반환한 `state`는 무시됨) |

## 주의할 점

1. **가상 모델은 다른 가상 모델로 라우팅할 수 없습니다**: `route()`는 반드시 `ctx.modelRegistry.find(...)`로 조회한 자격 증명이 있는 **물리 모델**을 반환해야 합니다.
2. **상태(`state`) 변경 시에만 새 객체를 반환하세요**: Pi는 `undefined`나 `request.state`와 같은 참조가 아닌 객체가 반환될 때마다 세션 브랜치에 새 상태 엔트리를 기록합니다. 상태가 변하지 않았다면 `request.state`를 그대로 돌려주세요.
3. **프로바이더 이름 선택**: `provider: "router"`처럼 기존 물리 프로바이더와 겹치지 않는 ID를 쓰면 별도 자격 증명 없이 가상 모델이 항상 선택 목록에 표시됩니다. 단, `route()`가 반환하는 물리 모델의 프로바이더에는 유효한 자격 증명(`models.json` `apiKey` 또는 로그인)이 있어야 합니다.
4. **턴 중간 모델 전환과 프롬프트 캐시**: `continuation`마다 모델을 자주 바꾸면 프로바이더 프롬프트 캐시가 계속 무효화됩니다. `router/smart`처럼 턴 내부는 sticky로 고정하거나 `router/phased`처럼 계획→구현 경계에서 단 한 번만 전환하는 설계가 실무 표준입니다.
5. **기본 `defaultThinkingLevel: "medium"` 클램핑 주의**: Pi의 기본 thinking level은 `"medium"`입니다. 가상 모델이 `thinkingLevels: ["low", "high"]`처럼 `"medium"`을 빼고 선언하면, 사용자가 레벨을 지정하지 않았을 때 `"medium"`이 `"high"`로 상향 클램핑됩니다. 기본 선택에서 균형(의도 기반) 분기를 원한다면 `thinkingLevels: ["low", "medium", "high"]`로 `"medium"`을 포함하세요.
6. **라우터 상태 저장 형식**: `route()`가 반환한 `state`는 세션 JSONL에 `type: "custom"`, `customType: "pi.virtual-model-state"` 엔트리로 저장됩니다.
