# 1. `config.yml`, 프로필 격리, 멀티모델 역할 라우팅

기준 버전: **omp/19.8.11** · 관련 예제: [OMP-01](../../../examples/omp/01-config-and-profiles/)

## YAML 설정 계층과 오버레이

- 전역: `~/.omp/agent/config.yml` (모델 카탈로그: `~/.omp/agent/models.yml`)
- 프로젝트: `<cwd>/.omp/config.yml`
- 실행 오버레이: `--config overlay.yml` (여러 번 중첩 가능)
- CLI 조회·수정: `omp config path`, `omp config list --scope project --json`, `omp config get/set/reset`

```yaml
# .omp/config.yml
tools:
  approvalMode: write   # always-ask | always-ask-cached | write | yolo
tui:
  motion: reduced
```

## 프로필 격리와 셸 별칭

```bash
omp --profile work --alias omp-work   # 인증·세션·설정·캐시가 완전히 분리된 전용 명령 생성
OMP_PROFILE=experiment omp -p "..."
```

## 멀티모델 역할 라우팅과 비용·시간 가드

OMP는 하나의 세션에서 작업 성격에 따라 여러 모델을 역할별로 나누어 배정합니다.

| 플래그 | 역할 |
|---|---|
| `--model` | 주 구현 모델 (퍼지 매칭: `opus`, `gpt-5.2` 등) |
| `--smol` (`PI_SMOL_MODEL`) | 가벼운 작업·요약·빠른 구현용 경량 모델 |
| `--slow` (`PI_SLOW_MODEL`) | 깊은 원인 분석·추론용 모델 |
| `--plan` (`PI_PLAN_MODEL`) | 아키텍처 설계·플랜 모드 전용 모델 |
| `--preset <이름>` | 역할별 모델 + 기본 thinking level 조합을 한 번에 전환 |
| `--prewalk` / `--plan-yolo` | 강한 모델로 계획을 세운 뒤 첫 수정 시점에 자동으로 `--smol` 모델로 전환해 비용 절감 |
| `--advisor` | 매 턴을 수동 검토해 조언 노트를 주입하는 어드바이저 런타임 |
| `--warn-cost` / `--max-cost` / `--max-time` | 세션(서브에이전트 포함) 달러 지출 및 실행 시간 상한 강제 (`--max-cost` 초과 시 exit 3) |
