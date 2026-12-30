# 5. 보안(`auth-broker`/`secrets`), CI 스키마 강제, 문제 해결

기준 버전: **omp/19.8.11** · 관련 예제: [OMP-09](../../../examples/omp/09-headless-output-schema/), [OMP-10](../../../examples/omp/10-combined-engineering/)

## 자격증명 보호 (`secrets`, `auth-broker`, `auth-gateway`)

- **`omp secrets`**: 암호화된 이름별 비밀값 저장소 (소스/프롬프트 하드코딩 방지)
- **`omp auth-broker` / `omp auth-gateway`**: API 키나 OAuth 토큰을 에이전트 실행 환경 변수에 직접 노출하지 않고, 별도 볼트/HTTP 프록시 계층이 인증 헤더를 붙여 모델 제공자로 전달하도록 격리할 수 있습니다.

## CI/파이프라인용 구조화 출력 (`--output-schema`)

```bash
omp -p --mode json --no-tools \
  --output-schema report.schema.json \
  --output-schema-mode strict \
  "보안 감사 결과를 제출해줘"
```

- `--no-tools` 상태에서도 전용 **`yield`** 도구가 자동 주입됩니다.
- 모델이 JSON Schema / JTD를 만족하는 데이터를 제출하면 `yielded: true`로 정상 종료(exit 0), 제출하지 않거나 스키마를 어기면 strict 모드에서 **exit 4**로 실패합니다(OMP-09에서 검증).

## 자주 만나는 증상별 진단표

| 증상 | 원인 | 해결 |
|---|---|---|
| Extension에서 `undefined is not an object` | `const { on } = pi`처럼 바인딩되지 않은 메서드 구조분해 | 반드시 `pi.on(...)`, `pi.registerTool(...)`로 호출 |
| TTSR `astCondition` 테스트가 건너뛰어짐 | AST 매칭에는 파일 확장자 정보가 필요 | `omp ttsr test --source tool --path src/foo.ts ...`처럼 `--path` 지정 |
| Mock LLM 테스트에서 앞쪽 5~7개 요청에 `tools`가 비어 있음 | OMP가 보조 프로브/초기화 요청을 먼저 보냄 | `FakeLLM.main_requests()`로 `tools`가 있는 본 요청만 필터링 + `--no-title --no-judge --no-spotlight --offline` 지정 |
| `omp render-system` 결과가 예상과 다름 | 전역/프로젝트/프로필 설정이 겹침 | `omp config path`, `omp config list --scope project --json`으로 계층 확인 |
