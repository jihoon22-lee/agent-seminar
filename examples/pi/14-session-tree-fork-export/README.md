# PI-14: 트리형 JSONL 세션 생성, `--fork` 분기, `--export` HTML 리포트

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: pi 1.11.0

## 무엇을 보여 주나

Pi의 모든 세션은 `id`와 `parentId`를 갖는 트리형 JSONL 파일로 저장됩니다.

1. 1차 실행으로 영속 JSONL 세션을 생성합니다.
2. `--fork <session.jsonl>`로 원본 세션을 건드리지 않고 새 세션 파일로 분기해 후속 질문을 이어갑니다.
3. `pi --export <session.jsonl> report.html`로 팀원과 브라우저에서 바로 공유할 수 있는 단일 HTML 문서를 생성합니다.

## 따라 하기

```bash
cd examples/pi/14-session-tree-fork-export
python3 check.py
```
