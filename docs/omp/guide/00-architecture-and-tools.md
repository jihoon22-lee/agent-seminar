# 0. Oh-My-Pi (`omp`) 아키텍처와 IDE급 내장 도구

모든 내용은 **omp/19.8.11**에서 직접 실행해 확인했습니다.

## Pi에서 출발해 정반대 철학으로

Pi가 "기본 도구 4개 + 최소 코어"를 지향한다면, Oh-My-Pi(`omp`)는 **"실무 엔지니어링에 필요한 IDE급 도구와 오케스트레이션을 처음부터 배터리 포함(Batteries-Included)으로 내장한다"**는 철학을 택했습니다.

### 기본 내장 도구 스펙트럼

| 분류 | 내장 도구 | 역할 |
|---|---|---|
| 파일·검색 | `read`, `edit`, `write`, `bash`, `grep`, `glob`, `find` | 파일 편집 + 시맨틱 코드 검색(`find`) |
| **IDE 엔진** | **`lsp`**, **`ast_edit`**, **`ast_grep`**, **`debug`**(DAP) | 심볼 정의/참조, Tree-sitter AST 구조 리라이트, 실시간 디버거 |
| **실행·브라우저** | **`eval`** (Python/JS + Browser / Computer Use) | 코드 셀 실행, 브라우저/데스크톱 제어, `judge()` 판별 |
| **오케스트레이션** | `task`, `wait`, `todo`, `ask` | Worktree 병렬 서브에이전트 실행 및 비동기 대기 |
| **기억·복구 (선택)** | `checkpoint`/`rewind`, `retain`/`recall`/`reflect`/`learn`, `manage_skill`, `security_scan` | 장기 기억, 탐색 전 체크포인트 되돌리기 |

## 내부 URL 프로토콜과 프롬프트 투명성

OMP는 `skill://<name>`, `agent://<id>`, `agent://peers`, `help://read/urls` 같은 내부 URI를 통해 에이전트가 스킬·서브에이전트·도움말에 접근합니다.
무엇보다 **`omp render-system`**과 **`omp toks`**(오프라인 토크나이저)로 실제 모델에 전달되는 시스템 프롬프트·도구 스키마·토큰 비용을 모델 호출 없이 투명하게 점검할 수 있습니다([OMP-02](../../../examples/omp/02-render-system-toks/)).
