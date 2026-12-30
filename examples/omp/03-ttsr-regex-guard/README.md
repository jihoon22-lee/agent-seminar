# OMP-03: TTSR (Time-Traveling Stream Rules) 작성과 단위 테스트

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

**TTSR**(Time-Traveling Stream Rules)는 OMP의 대표 기능입니다.
긴 규칙을 처음에 시스템 프롬프트에 다 넣어 두면 모델이 잊어버리지만, TTSR은 **모델의 스트림이나 도구 인자에 금지 패턴이 나타나는 순간 실시간으로 가로채 스트림을 되감고 해당 규칙을 주입**합니다.

- `condition`: 트리거 정규식 목록
- `scope`: 평가 대상 제한 (`tool:bash`, `tool:edit(*.ts)`, `tool:write(*.ts)`, `text`, `thinking`)
- `omp ttsr list --json` / `omp ttsr test --json`으로 모델 없이 규칙의 정확도를 단위 테스트할 수 있습니다.

## 따라 하기

```bash
cd examples/omp/03-ttsr-regex-guard
omp ttsr list
omp ttsr test --source tool --tool bash "git push origin main --force"
omp ttsr test --source tool --tool edit --path src/app.ts "const x: any = 1;"
python3 check.py
```
