# V2-02: 설정 계층과 `{ action, resource, effect }` 정책 평가

- **난이도**: ★★☆ · **모델**: 불필요 · **기준**: opencode v2.6.7

## 무엇을 보여 주나

1. `opencode --standalone debug config`가 **설정 소스 배열**(`directory`, `document`)로 계층 출처를 투명하게 보여 주는 방식.
2. `opencode --standalone debug agents`로 `build` 등 기본 에이전트에 적용된 최종 `permissions` 목록(`*.env` 기본 `ask`, `*.env.example` `allow` 등)을 확인하는 방법.
3. 프로젝트 `opencode.jsonc`에서 `effect: "deny"`로 막은 `shell` 명령(`git push`)과 파일(`*.secret`)이 `--auto` 실행에서도 실제로 차단되는지 확인합니다.

## 따라 하기

```bash
cd examples/opencode-v2/02-config-layers-policy
opencode --standalone debug config
opencode --standalone debug agents
python3 check.py
```
