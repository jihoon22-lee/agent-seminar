# V2-03: `--standalone` 격리와 `--worktree` 병렬 작업 공간

- **난이도**: ★☆☆ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

OpenCode v2는 기본적으로 사용자 계정의 **공유 백그라운드 서비스**(`opencode service`)에 연결됩니다.
자동화·테스트·CI에서는 `--standalone`으로 전용 임시 서버를 띄워 기존 서비스와 완전히 격리할 수 있고, `--worktree`를 붙이면 메인 작업 트리를 건드리지 않는 독립된 Git worktree에서 세션을 실행합니다.

## 따라 하기

```bash
cd examples/opencode-v2/03-standalone-worktree
python3 check.py
```

## 핵심 플래그

- `--standalone`: 백그라운드 서비스 대신 일회용 프라이빗 서버 실행
- `--worktree [이름]`: detached HEAD git worktree를 자동 생성해 작업 격리
- `--archived`: 세션 목록을 어지럽히지 않도록 아카이브 상태로 생성 (스크립트·CI용)
- `--format json`: 구조화된 JSONL 이벤트 스트림 출력
