# OMP-19: 컨텍스트 체크포인트(`checkpoint`/`rewind`) & 세션 이관 CLI(`pack`/`unpack`/`moved`/`lease`)

- **난이도**: ★★★ · **모델**: 불필요 (`FakeLLM` + CLI) · **기준**: `omp/19.8.11`

## 목적

장기 탐색에서 컨텍스트 창을 깨끗하게 유지하는 **체크포인트·되감기**(`checkpoint` / `rewind`)와, 로컬·클라우드·다른 워크스테이션 사이에서 세션을 손실 없이 옮기는 **세션 수명주기 및 이관 CLI**를 end-to-end로 검증합니다.

1. **컨텍스트 체크포인트(`checkpoint` / `rewind`)**:
   - 탐색 시작 전 `checkpoint(goal=...)`을 찍고, 대용량 로그 `read` 같은 중간 탐색을 수행한 뒤 `rewind(report=...)`를 호출하면 중간 도구 호출과 노이즈가 대화 히스토리에서 완전히 제거되고 간결한 `report`만 남습니다.
   - 중첩 `checkpoint` 금지(`Checkpoint already active.`)와 비활성 `rewind` 차단(`No active checkpoint.`) 가드까지 검증합니다.
2. **세션 수명주기 CLI**: `--session-id <uuid>`(결정적 ID), `--continue`(이어쓰기), `--fork <id>`(분기), `--export <session> <out.html>`(HTML 리포트 내보내기)
3. **머신 간 세션 이관 CLI**: `omp session pack` → `omp session unpack --cwd <new-dir>` → `omp session moved --to cloud`(로컬 사본 stale 표시 및 재개 시 자동 포크) → `omp session lease --json`(실행 중 점유 확인)

## 파일 구성

```text
19-checkpoint-rewind-and-session-transfer/
├── .omp/
│   └── config.yml        # checkpoint.enabled: true
├── fixtures/
│   └── incident-log.txt  # 노이즈 디버그 라인 + 근본 원인 코드 1줄이 섞인 탐색 픽스처
├── check.py              # 12개 격리 자동 검증 (모든 세션/아카이브/HTML은 sb.root 내부 생성)
└── README.md             # 이 문서
```

## 검증 명령

```bash
cd examples/omp/19-checkpoint-rewind-and-session-transfer

# 1) 체크포인트 활성화 설정 확인
omp config list --json --scope=project

# 2) 세션 이관 CLI 도움말 확인
omp session --help

# 3) 자동 검증 전체 실행 (모든 임시 세션·tar·HTML은 sb.root에 생성 후 자동 정리)
python3 check.py
```

## 핵심 포인트

### 1. `checkpoint` → 탐색 → `rewind` 컨텍스트 변화

| 시점 | 메시지 수 | 원시 로그 노이즈(`VERBOSE_DEBUG_NOISE_01`) | 핵심 요약(`ROOT_CAUSE_CODE=...`) |
|---|---|---|---|
| `req[2]` (탐색 중, `read` 직후) | 증가 (6개) | 컨텍스트에 **포함됨** | 포함됨 |
| `req[3]` (`rewind` 직후) | 축소 (4개) | 컨텍스트에서 **완전 제거됨** | `Report:` 블록으로 **유지됨** |

### 2. 머신 A → 머신 B 세션 이관 흐름

```text
[Machine A: ws_a]
  omp --session-id <UUID> ...          # 1) 세션 생성
  omp --continue ...                   # 2) 대화 이어쓰기
  omp --fork <UUID> ...                # 3) 필요 시 분기
  omp --export <sess.jsonl> out.html   # 4) 공유용 HTML 내보내기
  omp session pack <sess.jsonl> a.tar  # 5) 아카이브 패키징
  omp session moved <sess.jsonl> --to cloud  # 6) A 복사본에 departed 마커 기록
        │
        ▼ (a.tar 전송)
[Machine B: ws_b, 별도 PI_CODING_AGENT_DIR]
  omp session unpack a.tar --cwd <ws_b>      # 7) 새 작업 디렉터리로 복원
  omp --resume <UUID> ...                    # 8) A의 대화 이력을 그대로 이어서 실행
```

## 주의할 점

- **`checkpoint.enabled`의 기본값은 `false`입니다**: 켜지 않고 `--tools read,checkpoint,rewind`를 넘기면 **종료 코드 `2`** (`Error: Built-in tools unavailable in this session: checkpoint, rewind.`)로 즉시 종료됩니다.
- **같은 `PI_CODING_AGENT_DIR` 안에서 `session unpack`을 실행하면 기존 복사본을 대체합니다 (`omp/19.8.11` 실측)**: 동일 에이전트 디렉터리에서 `pack` 후 바로 다른 `--cwd`로 `unpack`하면 `Replaced the local copy of this session (<id>).` 메시지와 함께 원래 `ws_a` 위치의 `.jsonl`을 이동(교체)합니다. 머신 간 이관을 시뮬레이션하거나 원본에 `session moved`를 남기려면 `check.py`처럼 머신 B용 `PI_CODING_AGENT_DIR`을 분리해야 합니다.
- **`omp session moved --to <target>` 이후 로컬 사본을 다시 `--resume`하면 자동으로 포크됩니다**: 원본 `.jsonl` 끝에는 `customType: "session-transfer"` (`details: {"kind": "departed", "to": "cloud"}`) 항목이 기록되고, 실수로 구 머신에서 재개해도 원본 이력을 덮어쓰지 않고 새 세션 파일로 분기합니다.
- **`omp --export`의 HTML 페이로드는 base64 인코딩 JSON입니다 (`omp/19.8.11` 실측)**: 내보낸 `.html` 파일은 평문 문자열 대신 `<script id="session-data">` 안에 base64로 인코딩된 `{header, entries}` JSON을 내장합니다. 자동 검증이나 후처리 스크립트에서 내용을 검사하려면 해당 태그를 base64 디코딩해야 합니다.
- **완료된 체크포인트에서 `rewind`를 한 번 더 호출하면 전용 안내가 반환됩니다**: 체크포인트가 한 번도 없을 때는 `No active checkpoint.`, 이미 활성 체크포인트가 있을 때 중첩 `checkpoint`를 부르면 `Checkpoint already active.`, 이미 `rewind`로 완료된 뒤 다시 `rewind`를 부르면 `Checkpoint already completed; continue from the retained rewind report...`가 반환됩니다.
- **`omp session lease --json -- <id1> <id2>`의 `--` 구분자**: 세션 ID가 `-`로 시작할 수 있으므로 `--` 뒤에 ID 목록을 전달하는 것이 안전합니다.
