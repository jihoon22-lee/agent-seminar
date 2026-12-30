# pi 발표 준비 메모 (`1.11.0`)

발표 시간은 60분(질문 5분 포함)이며, 슬라이드에서 `S` 키로 **짧은 버전**을 켜면 핵심 장표 중심으로 60분에 맞출 수 있습니다.

## 전날: 데모 환경 점검

1. **버전 확인**: `pi --version`이 `1.11.0`인지 확인합니다.
2. **예제 10개 자동 검증**:
   ```bash
   python3 tools/run_checks.py pi
   ```
   Pi는 가벼워서 10개 전체 검증이 약 15~20초 안에 모두 `OK`로 끝납니다(인터넷/모델 한도 불필요).
   모든 검사는 `--agent-dir` 임시 폴더와 `--no-session`을 사용하므로 평소 `~/.pi/agent` 설정을 건드리지 않습니다.

## 60분 시간 배분 (짧은 버전 `S`)

| 장 | 시간 | 핵심 데모 / 예제 |
|---|---|---|
| 1. 들어가며: 미니멀 코어 철학 | 6분 | PI-01 기본 도구 4개와 트리형 세션 |
| 2. 설정, 모델 & Project Trust | 8분 | PI-01 `--approve` vs `--no-approve`, PI-02 `models.json` |
| 3. 프롬프트 템플릿 & 스킬 | 9분 | PI-03 `/review`, PI-04 `disable-model-invocation` |
| 4. MCP & QuickJS Codemode | 12분 | PI-05 4종 Exposure, PI-06 50개→5개 필터링 + `store()` |
| 5. Extensions (`ExtensionAPI`) | 13분 | PI-07 `.env` 차단, PI-08 TypeBox 커스텀 도구 |
| 6. Pi Packages & RPC 자동화 | 7분 | PI-09 `!legacy.ts` 필터링, PI-10 `--mode rpc` |
| 7. 종합 & 질문 | 5분 | 부록 마이그레이션 표·진단 명령 |
