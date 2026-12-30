# OMP-06: 번들 서브에이전트 추출(`omp agents unpack`)과 커스텀 에이전트 정의

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

OMP는 `task` 도구로 병렬 실행할 수 있는 **5개의 번들 서브에이전트**(`reviewer`, `scout`, `security-reviewer`, `sonic`, `task`)를 내장하고 있습니다.

1. `omp agents unpack --project` (또는 `--dir <경로>`)로 번들 에이전트 마크다운 원본을 꺼내 팀 규칙에 맞게 커스터마이징할 수 있습니다.
2. `.omp/agents/auditor.md`처럼 읽기 전용 커스텀 서브에이전트를 추가하고, TTSR 룰의 `agents:` 필드와 연결해 에이전트별 가드레일을 부여할 수 있습니다.

## 따라 하기

```bash
cd examples/omp/06-agents-unpack-custom
omp agents unpack --dir /tmp/omp-agents --json
python3 check.py
```
