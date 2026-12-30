# 2. Rules와 TTSR (Time-Traveling Stream Rules)

기준 버전: **omp/19.8.11** · 관련 예제: [OMP-03](../../../examples/omp/03-ttsr-regex-guard/), [OMP-04](../../../examples/omp/04-ttsr-agent-and-scan/), [OMP-11](../../../examples/omp/11-ttsr-ast-condition/)

## 왜 TTSR인가?

`AGENTS.md`에 50가지 금지 규칙을 써 두어도 대화가 길어지면 모델은 규칙을 잊고 `git push --force`나 `: any`를 출력합니다.
**TTSR(Time-Traveling Stream Rules)**는 정적 규칙을 미리 다 주입하지 않고, **모델의 출력 스트림·사고(thinking)·도구 인자(`edit`/`write`/`bash`)를 실시간 감시하다 금지 패턴이 등장하는 순간 스트림을 되감고 해당 규칙을 바로 주입해 교정**합니다.

## TTSR 프론트매터 구조 (`.omp/rules/*.md`)

```markdown
---
description: Disallow explicit any type in TypeScript edits
condition:
  - ':\s*any\b'
scope:
  - 'tool:edit(*.ts)'
  - 'tool:write(*.ts)'
agents:
  - scout
interruptMode: always
repeatMode: once
---
TypeScript 코드에 `: any`를 직접 쓰지 마세요.
```

- `condition`: 정규식 트리거 목록 (정규식 대신 Tree-sitter 패턴을 쓰는 `astCondition`도 지원! OMP 기본 내장 26개 룰 중 Go 벤치마크 룰 등이 `astCondition`을 사용)
- `scope`: 평가 대상 제한 (`text`, `thinking`, `tool:bash`, `tool:edit(*.ts)`, `tool:write(*.go)` 등)
- `globs`: 세션에 일치 파일이 있을 때만 활성화하는 경로 게이트
- `agents`: 특정 서브에이전트(`scout`, `foreman-*`, `main`)에만 적용

## 모델 없는 단위 테스트와 코드베이스 스캔

```bash
omp ttsr list --json
omp ttsr test --json --source tool --tool bash "git push origin main --force"
omp ttsr test --agent scout --source tool --tool bash "kubectl apply -f prod.yaml"
omp ttsr scan -r .omp/rules/no-hardcoded-secret.md src/
```

> **성능 주의**: TTSR 정규식은 메인 스레드 스트림 버퍼 위에서 동기 평가되므로, 지수 백트래킹이 발생하는 복잡한 정규식은 피하세요.
