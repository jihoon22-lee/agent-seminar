# V2-17: 세션 수명주기 관리(`--title`, `--file`, `--continue`, `--fork`, `export`, `stats`, `delete`)

- **난이도**: ★☆☆ · **모델**: 불필요(자동 검증은 `FakeLLM` 사용) · **기준**: opencode `v2.6.7`

## 무엇을 보여 주나

실무에서 에이전트 세션은 일회성 질문에 그치지 않습니다. 배포 컨텍스트 파일을 첨부해 세션을 시작하고, 이어서 후속 지시를 내리고, 위험한 실험을 해 보기 전에 세션을 분기(`--fork`)해 비교한 뒤, 감사·공유용으로 JSON 내보내기(`session export`)와 통계 집계(`stats --json`)를 거쳐 정리(`session delete`)하는 전체 수명주기를 다룹니다.

이 예제는 실제 `opencode v2.6.7` 바이너리에서 다음 흐름을 검증합니다.

1. `--title`로 의미 있는 제목을 붙이고 `--file`로 로컬 컨텍스트 파일을 첨부해 **비아카이브 세션** 생성
2. `opencode session list --format json` 목록 조회와 `--archived`의 메타데이터(`info.time.archived`) 및 `--continue` 격리 동작 확인
3. `--continue`(`-c`)가 더 최근의 `--archived` 세션을 건너뛰고 비아카이브 세션을 이어가는 동작과 `--session <id>` 명시적 이어가기
4. `--session <id> --fork`로 대화 이력을 통째로 복제한 독립 분기 세션(`(fork #1)`) 생성
5. `opencode session export <id>` JSON 덤프, `opencode stats --json` 사용량 통계, `opencode session delete <id>` 정리 및 없는 ID 삭제 오류 처리

## v1 대비 변화와 핵심 개념

| 기능 | 핵심 CLI 명령 (`v2.6.7`) | 동작 및 실무 포인트 |
| --- | --- | --- |
| 비아카이브 세션 생성 | `opencode run --title "..." --file ctx.txt "..."` | `info.time.archived` 없이 생성되어 `--continue` 대상이 됨 |
| CI/스크립트 아카이브 실행 | `opencode run --archived ...` | `info.time.archived` 타임스탬프가 찍히며 `--continue` 대상에서 제외됨 |
| 세션 이어가기 | `--session <id>` / `--continue` (`-c`) | 이전 턴 메시지와 파일 첨부 문맥을 그대로 유지 |
| 세션 분기 | `--session <id> --fork "..."` | 원본 세션을 건드리지 않고 `<원본 제목> (fork #1)` 새 세션 생성 |
| 내보내기 / 가져오기 | `opencode session export [--sanitize] <id>` / `import` | `{"info": {...}, "messages": [...]}` JSON 스키마로 백업·공유(`--sanitize`로 민감정보 마스킹 가능) |
| 사용량 통계 | `opencode stats --json` | `sessions`, `subagents`, `prompts`, `steps`, `tokens`, `models`, `tools` 집계 |
| 세션 삭제 | `opencode session delete <id>` | 대상 세션과 하위 자식 세션 삭제(독립 fork 세션은 유지됨) |

## 파일 구성

```text
17-session-lifecycle-and-fork/
├── README.md            이 문서
├── sample-context.txt   --file 첨부 검증용 샘플 배포 릴리스 컨텍스트 파일
└── check.py             생성 → 목록 → 아카이브 격리 → 이어가기 → 분기 → 내보내기 → 통계 → 삭제 검증
```

## 실행 방법

### 1. 자동 검증 실행 (권장, 모델 불필요)

```bash
cd examples/opencode-v2/17-session-lifecycle-and-fork
python3 check.py
```

격리된 `OpenCodeV2Sandbox` 내 임시 작업 폴더에서 9개 검증을 순서대로 실행하므로 사용자의 실제 세션 DB(`~/.local/share/opencode/opencode.db`)를 전혀 건드리지 않습니다.

### 2. 수동으로 세션 수명주기 실습하기

실제 환경에서 테스트할 때는 `--standalone`과 임시 XDG 디렉터리를 주면 개인 세션 기록과 섞이지 않습니다.

```bash
cd examples/opencode-v2/17-session-lifecycle-and-fork

# 1) 제목과 첨부 파일을 지정해 새 세션 시작
opencode --standalone run --title "Release Audit" --file sample-context.txt "핵심 배포 조건만 요약해줘"

# 2) 세션 ID 확인
opencode --standalone session list --format json

# 3) 방금 세션 이어가기 (-c)
opencode --standalone run --continue "롤백 기준도 한 줄로 제안해줘"

# 4) 현재 시점에서 대안 실험용 분기(fork) 만들기
opencode --standalone run --continue --fork "카나리 비율을 5%로 낮추면 어떤 장단점이 있을까?"

# 5) JSON 내보내기 및 사용량 통계 확인
opencode --standalone session export <SESSION_ID> > exported-session.json
opencode --standalone stats --json

# 6) 테스트 세션 삭제
opencode --standalone session delete <SESSION_ID>
```

## 기대 결과

`python3 check.py` 실행 시 9개 검증이 모두 통과합니다.

```text
[PASS] 1) --title과 --file로 비아카이브 세션 생성 및 첨부 파일 내용 전달
[PASS] 2) opencode session list --format json에 생성된 세션 ID와 제목 노출
[PASS] 3) --archived 세션은 export info.time.archived 타임스탬프가 기록되고 일반 세션에는 없음
[PASS] 4) --continue가 최신 --archived 세션을 건너뛰고 orig_sid를 이어가며 1턴 문맥 유지
[PASS] 5) --session <id>로 동일 세션 이어가기 및 2턴 문맥(MARKER-BETA-17) 유지
[PASS] 6) --fork가 새 세션 ID·(fork #1) 제목을 생성하고 기존 대화 이력을 상속
[PASS] 7) opencode session export <id>가 info와 messages를 포함한 완전한 JSON 출력
[PASS] 8) opencode stats --json이 세션·프롬프트·스텝·토큰 통계를 JSON으로 집계
[PASS] 9) session delete가 대상 세션만 제거(fork 보존)하며 존재하지 않는 ID 삭제는 실패
== 9 checks, 0 failed, 0 warnings
```

## 실전 함정 및 주의사항

1. **`v2.6.7`의 `--archived`와 `session list` 차이**: `--archived` 플래그는 세션 메타데이터에 `info.time.archived`를 기록해 TUI와 `--continue` 자동 선택 대상에서는 제외하지만, `v2.6.7`의 `opencode session list --format json` CLI 출력에는 여전히 함께 표시됩니다. 반대로 `--continue`는 아카이브 세션을 확실히 건너뛰고 직전 비아카이브 세션을 이어갑니다.
2. **프로젝트 디렉터리 기준 필터링**: `opencode session list`는 현재 작업 디렉터리(프로젝트 ID)에 속한 최상위 세션만 최신순으로 보여 줍니다. 다른 폴더에서 실행하면 방금 만든 세션이 보이지 않을 수 있습니다.
3. **`--fork`는 독립된 최상위 세션을 만듭니다**: 분기된 세션은 서브에이전트 같은 자식(child) 세션이 아니라 독립된 형제 세션으로 기록됩니다. 따라서 원본 세션을 `session delete`로 지워도 분기 세션은 삭제되지 않고 보존됩니다.
4. **대용량 파일 `--file` 첨부 주의**: `--file`로 넘긴 파일 내용은 그대로 프롬프트 컨텍스트에 실립니다. 로그 전체나 바이너리 대신 핵심 발췌 파일만 첨부하고, 큰 저장소 탐색은 에이전트의 `read`/`grep` 도구에 맡기는 편이 토큰 비용 면에서 유리합니다.
5. **외부 공유 시 `--sanitize` 활용**: `opencode session export --sanitize <id>` 옵션을 쓰면 대화 기록과 파일 내용의 민감 정보를 마스킹한 JSON을 내보낼 수 있습니다.
