# omp 발표 준비 메모 (`19.8.11`)

발표 시간은 60분(질문 5분 포함)이며, 슬라이드에서 `S` 키로 **짧은 버전**을 켜면 핵심 장표 중심으로 60분에 맞출 수 있습니다.

## 전날: 데모 환경 점검

1. **버전 확인**: `omp --version`이 `omp/19.8.11`인지 확인합니다.
2. **예제 10개 자동 검증**:
   ```bash
   python3 tools/run_checks.py omp
   ```
   모든 검사는 `PI_CODING_AGENT_DIR` 임시 폴더와 `--no-session`을 사용하므로 `~/.omp/agent` 설정·세션을 건드리지 않습니다.

## 60분 시간 배분 (짧은 버전 `S`)

| 장 | 시간 | 핵심 데모 / 예제 |
|---|---|---|
| 1. 들어가며: Pi에서 왜 OMP로? | 6분 | OMP-02 `render-system` & `toks` |
| 2. `config.yml`, 프로필 & 멀티모델 라우팅 | 10분 | OMP-01 `--scope project`, `--config` |
| 3. Rules & TTSR (실시간 스트림 가드레일) | 12분 | OMP-03 `ttsr test`, OMP-04 `--agent` & `ttsr scan` |
| 4. 스킬, Skillshare & MCP | 8분 | OMP-05 `--skills`, OMP-07 `--only-mcp` |
| 5. Extensions & Plugin 마켓플레이스 | 10분 | OMP-08 `ExtensionAPI` 가드 |
| 6. 서브에이전트, Worktree, 보안 & CI | 9분 | OMP-06 `agents unpack`, OMP-09 `--output-schema` |
| 7. 종합 & 질문 | 5분 | OMP-10 종합 팀 셋업 · 부록 |
