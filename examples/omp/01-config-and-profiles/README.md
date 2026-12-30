# OMP-01: `config.yml` 계층, `--config` 오버레이, 프로필 격리

- **난이도**: ★☆☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

1. OMP는 JSON 대신 **YAML(`~/.omp/agent/config.yml`, `<cwd>/.omp/config.yml`)**로 설정을 관리합니다.
2. `omp config list --scope project --json`으로 프로젝트 층에서 덮어쓴 키만 골라 보고, `--config overlay.yml`로 일회성 오버레이를 얹을 수 있습니다.
3. `OMP_PROFILE` / `--profile work` (+ `--alias omp-work`) 또는 `PI_CODING_AGENT_DIR`로 업무/개인/실험 환경을 완전히 분리합니다.

## 따라 하기

```bash
cd examples/omp/01-config-and-profiles
omp config list --scope project --json
omp config get tui.motion --config overlay.yml
python3 check.py
```
