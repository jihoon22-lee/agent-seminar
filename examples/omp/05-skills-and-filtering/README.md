# OMP-05: 스킬 탐지(`skill://`), `--skills` 글롭 필터링, Skillshare

- **난이도**: ★☆☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

1. OMP는 `.omp/skills/`와 공용 `.agents/skills/`를 탐지하고 시스템 프롬프트에 `skill://<name>` 내부 URL 형태로 노출합니다.
2. 실행 시 `--skills "release-*"`로 필요한 스킬만 글롭 필터링하거나 `--no-skills`로 끌 수 있고, 팀/공개 공유는 `omp skill search/install/publish` (Skillshare 레지스트리 `skills.omp.sh`)로 관리합니다.

## 따라 하기

```bash
cd examples/omp/05-skills-and-filtering
omp render-system -p
python3 check.py
```
