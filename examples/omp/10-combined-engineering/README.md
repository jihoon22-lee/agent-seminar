# OMP-10: 종합 — `config.yml` + TTSR + Skill + MCP + Extension 팀 엔지니어링 셋업

- **난이도**: ★★★ · **모델**: 불필요 · **기준**: omp/19.8.11

## 무엇을 보여 주나

OMP의 5가지 확장 축이 한 저장소에서 빈틈없이 맞물리는 실전 구성입니다.

1. **`.omp/config.yml`**: 승인 모드(`write`)와 TUI 기본 정책 선언
2. **`.omp/rules/no-db-drop.md` (TTSR)**: `DROP TABLE` / `TRUNCATE TABLE` 패턴을 스트림·도구 단계에서 실시간 차단
3. **`.omp/skills/db-migration-guide/`**: 안전한 마이그레이션 절차(`skill://db-migration-guide`) 제공
4. **`.omp/mcp.json`**: 외부 지표 조회 MCP 서버(`metrics`) 연결
5. **`-e` Extension**: `.env` 접근 차단 및 감사 로그 기록

## 따라 하기

```bash
cd examples/omp/10-combined-engineering
python3 check.py
```
