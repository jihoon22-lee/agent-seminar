# opencode v2 발표 준비 메모 (`v2.6.7`)

발표 시간은 60분(질문 5분 포함)이며, 슬라이드에서 `S` 키로 **짧은 버전**을 켜면 핵심 슬라이드만으로 60분에 맞출 수 있습니다.

## 전날: 데모 환경 점검

1. **버전 확인**: `opencode --version`이 `opencode v2.6.7` 이상인지 확인합니다.
2. **백그라운드 서비스 상태 확인**:
   ```bash
   opencode service status
   ```
   발표 중 기존 개인 세션과 섞이지 않도록 모든 데모 명령은 `--standalone`을 붙이거나 별도 테스트 디렉터리에서 실행합니다.
3. **예제 10개 자동 검증**:
   ```bash
   python3 tools/run_checks.py opencode-v2
   ```
   모든 예제가 `OK`로 통과해야 합니다(약 30~40초 소요, 인터넷/모델 한도 불필요).
   v2에서는 `@opencode/plugin`이 런타임에 내장되어 있어 v1처럼 첫 실행 시 npm 설치로 70초 멈추는 문제가 없습니다.

## 60분 시간 배분 (짧은 버전 `S`)

| 장 | 시간 | 핵심 데모 / 예제 |
|---|---|---|
| 1. 들어가며 & v1 → v2 변화 | 6분 | V2-01 설정 정규화 비교 |
| 2. 공유 서비스 · 워크트리 | 8분 | V2-03 `--standalone` & `--worktree` |
| 3. 설정 계층 & 정책 | 9분 | V2-02 `debug config` · `debug agents` |
| 4. 스킬 & 핫리로드 | 8분 | V2-04 `.opencode/skills` + `.agents/skills` |
| 5. MCP v2 & Code Mode | 10분 | V2-05 `execute` + `<tool-repair>`, V2-06 원격 HTTP |
| 6. 플러그인 v2 (`Plugin.define`) | 11분 | V2-07 `.env` 차단, V2-08/09 `shell`/`permission` 훅 |
| 7. 종합 & 마무리 | 3분 | V2-10 종합 장애 분석 |
| 질문 | 5분 | 부록 치트시트·진단표 활용 |

## 단축키

- `S`: 60분 짧은 버전 토글 · `P`: 발표자 창 · `O`: 전체 보기 · `N`: 메모 · `H`: 메인 포털 복귀
