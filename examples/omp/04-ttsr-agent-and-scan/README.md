# OMP-04: 에이전트 스코프별 TTSR(`agents:`)과 코드베이스 스캔(`omp ttsr scan`)

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

1. **`agents:` 프론트매터**: 특정 서브에이전트(`scout` 등)에만 적용되는 TTSR 룰을 정의하고 `--agent scout` vs `--agent main`으로 차이를 테스트합니다.
2. **`omp ttsr scan`**: 에이전트 실행 때뿐 아니라, 이미 작성된 코드베이스(`sample-src/`) 전체를 TTSR 룰로 정적 스캔해 어떤 파일이 어떤 룰에 걸리는지 찾아냅니다(줄 번호는 나오지 않습니다). 위반이 있어도 종료 코드는 `0`이므로, CI에서는 `--json` 출력의 `summary.totalMatches`를 보고 실패시켜야 합니다.

## 따라 하기

```bash
cd examples/omp/04-ttsr-agent-and-scan
omp ttsr test --agent scout --source tool --tool bash "kubectl apply -f prod.yaml"
omp ttsr scan sample-src
python3 check.py
```
