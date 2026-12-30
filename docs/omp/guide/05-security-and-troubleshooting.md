# 5. 보안, 자동화, 종합 파이프라인과 문제 해결

이 문서는 **omp/19.8.11**을 팀과 CI에서 안전하게 쓰는 방법을 다룹니다. 무엇을 승인받을지 정하고, 비밀값을 관리하고, 결과를 기계가 읽을 수 있게 받고, 전체를 한 파이프라인으로 묶는 순서입니다. 마지막에는 34개 예제에서 확인한 증상별 해결표와 도입 점검표가 있습니다.
"직접 검증"은 예제가 확인한 동작이고, "실험"은 이 문서를 쓰며 격리된 환경에서 따로 실행해 본 결과입니다. 내장 문서만 근거면 "공식 문서 기준"이라고 적었습니다.

관련 예제: [OMP-09 `--output-schema`](../../../examples/omp/09-headless-output-schema/) · [OMP-10 팀 기본 구성](../../../examples/omp/10-combined-engineering/) · [OMP-22 인터셉터와 가드](../../../examples/omp/22-bash-and-tool-interceptors/) · [OMP-29 RPC](../../../examples/omp/29-rpc-mode-protocol-and-automation/) · [OMP-33 방식별 비교](../../../examples/omp/33-combined-three-ways-comparison/) · [OMP-34 CI/PR 감사](../../../examples/omp/34-combined-ci-pr-audit-platform/)

---

## 승인 모드: 기본값은 모두 허용

OMP를 설치하고 아무것도 바꾸지 않으면 **모든 도구가 묻지 않고 실행됩니다**. `tools.approvalMode`의 기본값이 `yolo`이기 때문입니다. 팀에 도입할 때 가장 먼저 정할 항목입니다.

도구는 읽기(`read`), 쓰기(`write`), 실행(`exec`)의 세 등급으로 나뉩니다. MCP 도구는 `write`, 등급을 밝히지 않은 커스텀 도구는 `exec`로 봅니다(공식 문서 `omp://approval-mode.md` 기준).

| 모드 | 묻지 않는 것 | 묻는 것 |
|---|---|---|
| `always-ask` | 읽기 | 쓰기, 실행 |
| `always-ask-cached` | 이미 허락한 파일·폴더 읽기 | 처음 보는 파일 읽기, 쓰기, 실행 |
| `write` | 읽기, 쓰기 | 실행 |
| `yolo` (기본) | 전부 | 없음 |

한 번만 바꾸려면 `--approval-mode write`를, 도구별로 정하려면 `tools.approval`을 씁니다. 도구별 정책은 `yolo`를 포함한 모든 모드에 적용됩니다. 아래는 공식 문서의 예시입니다.

```yaml
tools:
  approvalMode: write
  approval:
    bash: prompt
    read: allow
    mcp__filesystem_delete: deny
```

> **함정 — `-p`에서는 물어볼 사람이 없습니다**: `approvalMode: write`로 `-p`를 실행하고 `bash`를 부르면 `requires approval but no interactive UI available`이라며 거부됩니다(실험). 세션 자체는 종료 코드 0으로 끝나므로, 자동화에서는 필요한 도구를 `allow`로 미리 정하고 결과물을 따로 확인하세요.

> **함정 — `bash`만 막으면 `eval`이 남습니다**: `tools.approval.bash: deny`를 걸어도 `eval` 도구의 Python 셀에서 `subprocess`로 셸 명령을 실행할 수 있었습니다(실험). 셸을 막으려면 `tools.approval.eval`도 함께 정하세요.

읽기 전용 작업이라면 정책보다 도구를 줄이는 편이 확실합니다. `omp --no-tools --tools read,grep`으로 띄우면 모델이 보는 도구는 정확히 두 개입니다(OMP-14에서 직접 검증).

---

## 폴더 보호와 네 가지 차단 장치 (`OMP-22`)

### `tools.restrictedFolders`

지정한 폴더를 건드리는 호출은 모드와 상관없이 매번 승인을 받습니다. `-p`에서는 물어볼 수 없으므로 거부됩니다.

```yaml
tools:
  restrictedFolders:
    - ~/secrets
  approval:
    bash: prompt
    eval: prompt
```

> **함정 — 셸 명령 속 경로는 보지 않습니다**: 이 설정은 `read`, `write`, `edit`, `grep`처럼 경로를 인자로 받는 도구를 보호합니다. `bash`는 실행 위치만 보므로, 폴더 밖에서 `cat /vault/secret`을 실행하면 통과합니다(실험). 위 예시처럼 `tools.approval`에서 `bash`와 `eval`도 함께 정하세요.

### 어떤 장치를 고를까

| 하고 싶은 일 | 설정 | 규칙 형식 | 기본값 |
|---|---|---|---|
| 특정 명령을 허용·확인·금지 | `bash.patterns` | `*` 와일드카드 | 빈 목록 |
| `cat`, `grep` 대신 전용 도구를 쓰게 유도 | `bashInterceptor` | 정규식 + 대체 도구 | 꺼짐 |
| 여러 도구에 걸쳐 특정 내용을 차단 | `toolInterceptor` | 도구 목록 + 정규식 | 꺼짐 |
| 메인 체크아웃의 작업 유실 방지 | `bash.gitGuard` | 내장 규칙 | 꺼짐 |
| 조건이 복잡하거나 기록이 필요 | Extension `tool_call` | 코드 | — |

공식 문서의 구분이 기억하기 좋습니다. **실행해도 되는지**가 문제라면 `bash.patterns`, **다른 도구를 써야 하는지**가 문제라면 인터셉터입니다.

```yaml
bash:
  gitGuard: true
  patterns:
    - match: "terraform destroy*"
      approval: deny
```

`deny`는 `yolo`에서도 적용되고, `cd . && terraform destroy -auto-approve`처럼 명령을 이어 붙여도 막습니다(실험).

```yaml
toolInterceptor:
  enabled: true
  rules:
    - tools: ["bash"]
      pattern: 'PROD_DEPLOY_DIRECT'
      message: "INTERCEPTED_BASH: 프로덕션 직접 배포는 금지됩니다. CI/CD 승인 파이프라인을 사용하세요."
    - tools: ["write"]
      pattern: 'PRIVATE_SIGNING_SEED'
      message: "INTERCEPTED_WRITE: 서명 시드 문자열을 워크스페이스 파일에 기록할 수 없습니다."
```

`enabled`가 꺼져 있으면 규칙을 아무리 적어도 동작하지 않습니다. OMP-22는 스위치만 끈 대조군으로 이 점을 확인합니다. `bash.gitGuard`의 자세한 동작은 [4장](04-extensions-plugins-and-agents.md)에 있습니다.

> **함정 — 같은 배열도 적는 곳에 따라 다릅니다**: `bashInterceptor.patterns`를 `--config` 파일로 주면 기본 규칙 앞에 더해집니다. `~/.omp/agent/config.yml`에 직접 적으면 기본 규칙을 **대체**해서 `grep` 유도 같은 기본 동작이 사라집니다.

어느 장치도 완전한 격리는 아닙니다. 승인된 명령은 사용자 계정의 권한을 그대로 갖습니다. 믿을 수 없는 코드는 컨테이너나 별도 계정에서 실행하세요.

---

## 비밀값 관리 (공식 문서 기준)

이 절은 내장 문서 `omp://secrets.md`와 `omp://auth-broker-gateway.md`, CLI 도움말을 정리한 것이며 예제로 실행하지는 않았습니다.

### 모델에게 비밀값이 가지 않게 하기

| `secrets.enabled` | 동작 |
|---|---|
| `auto` (기본) | 붙여 넣은 글이 비밀값처럼 보이면 먼저 묻습니다. 환경 변수나 파일은 훑지 않습니다 |
| `on` | 여기에 더해 비밀값으로 보이는 환경 변수, `secrets.yml`, GitHub·AWS 같은 알려진 토큰 형식을 찾아 자리표시자로 바꿉니다 |
| `off` | 감지하지 않습니다 |

기본값 `auto`는 도구 결과에 섞인 토큰을 찾아 주지 않습니다. 로그나 설정 파일을 자주 읽는 팀은 `on`을 검토하세요. 사내 토큰처럼 형식이 특별한 값은 `.omp/secrets.yml`에 정규식으로 더하거나, OMP-12·27·34처럼 `tool_result` 훅에서 가립니다.

자주 쓰는 값은 이름을 붙여 저장합니다. `omp secrets add`로 암호화해 두고 프롬프트에서는 `@s:<이름>`으로 부릅니다.

### 제공자 자격 증명을 한곳에 모으기

| 구성 요소 | 역할 | 연결하는 쪽이 받는 것 |
|---|---|---|
| `omp auth-broker` | 로그인 정보를 보관하고 OAuth 토큰을 갱신 | 접근 토큰과 API 키. 갱신 토큰은 주지 않음 |
| `omp auth-gateway` | 모델 요청을 대신 보내는 프록시 | 자격 증명 없음. 게이트웨이용 토큰만 사용 |

믿을 수 있는 개발자 장비는 broker에, CI 컨테이너처럼 노출 위험이 큰 곳은 gateway에 연결하는 구성이 자연스럽습니다.

```bash
omp auth-broker serve                    # 기본 주소 127.0.0.1:8765
omp auth-broker login anthropic          # broker가 있는 장비에서 로그인
omp auth-broker status
omp auth-gateway serve                   # 기본 주소 127.0.0.1:4000, broker 주소 설정 필요
omp auth-gateway check                   # 401을 내는 자격 증명 찾기
```

암호화된 통신은 직접 준비해야 합니다. 공식 문서는 VPN이나 TLS를 붙인 리버스 프록시 뒤에 두라고 안내합니다. `--no-auth`는 그 장비의 누구나 호출할 수 있게 하므로 쓰지 마세요.

---

## 기계가 읽는 결과: `--output-schema`와 종료 코드 (`OMP-09`)

CI에서 "문제없어 보입니다" 같은 문장은 판정에 쓸 수 없습니다. JSON 스키마를 주면 모델은 `yield`라는 제출용 도구로 답해야 합니다.

```json
{
  "type": "object",
  "properties": {
    "status": { "type": "string", "enum": ["pass", "fail"] },
    "issues": { "type": "integer", "minimum": 0 },
    "summary": { "type": "string" }
  },
  "required": ["status", "issues", "summary"],
  "additionalProperties": false
}
```

```bash
omp -p --mode json --no-tools --output-schema report.schema.json "감사 결과를 제출해줘"
```

`yield`는 `--no-tools`를 줘도 자동으로 들어갑니다. `--output-schema-mode`의 기본값 `strict`는 스키마에 맞는 제출이 없으면 실행을 실패시킵니다.

| 종료 코드 | 뜻 | 확인한 예제 |
|---|---|---|
| `0` | 정상 종료 | 전체 |
| `2` | 꺼진 도구를 요청했거나 플래그 조합이 잘못됨 | 17, 19, 28, 32 |
| `3` | `--max-cost` 상한에 도달 | 16 |
| `4` | `strict`에서 스키마에 맞는 제출이 없음 | 09, 34 |

> **함정 — 종료 코드 0은 "합격"이 아닙니다**: `status`가 `fail`이거나 `verdict`가 `block`이어도, 형식만 맞으면 0입니다(OMP-34와 실험에서 확인). 배포를 막으려면 제출된 값을 꺼내 비교해야 합니다. 제출된 값은 `agent_end` 이벤트 안의 `yield` 메시지에 있습니다. 같은 이벤트의 `yielded: true`는 차례를 마쳤다는 표시일 뿐이라, 종료 코드 4로 끝난 실행에도 붙습니다(실험).
>
> ```bash
> jq -r 'select(.type=="agent_end")
>        | .messages[] | select(.toolName=="yield") | .details.data.verdict' audit.jsonl
> ```

---

## 다른 프로그램에서 조종하기: RPC (`OMP-29`)

한 번 묻고 끝나면 `-p`로 충분합니다. IDE나 봇처럼 프로세스를 띄워 둔 채 여러 번 주고받으려면 `omp --mode rpc`를 씁니다. 표준 입출력으로 한 줄에 JSON 하나씩 주고받는 방식입니다.

```text
클라이언트                                   omp --mode rpc --no-ui
  │◀── ready, available_commands_update ────────│  시작 신호
  ├── {"id":"s1","type":"get_state"} ──────────▶│
  │◀── {"id":"s1","type":"response",…} ─────────│  같은 id로 응답
  ├── {"id":"p1","type":"prompt","message":…} ─▶│
  │◀── response (접수됨) ───────────────────────│
  │◀── agent_start … tool_execution_* … ────────│  진행 이벤트
  │◀── prompt_result ───────────────────────────│  이번 답변 끝
  │◀── session_settled ─────────────────────────│  세션이 완전히 한가해짐
  └── stdin 닫기 ──────────────────────────────▶│  종료 코드 0
```

예제의 `rpc_client.py`는 표준 라이브러리만 쓰는 클라이언트입니다. 네 가지 규칙을 지킵니다.

1. **줄은 `\n`으로만 나눕니다.** JSON 문자열 안에 `U+2028` 같은 유니코드 줄 구분자가 들어올 수 있으므로 바이너리 파이프로 읽습니다.
2. **응답은 순서가 아니라 `id`로 찾습니다.** 진행 이벤트가 사이에 끼어듭니다.
3. **끝은 `session_settled`로 판단합니다.** `prompt_result`는 답변 하나가 끝났다는 뜻이고, 백그라운드 작업이 남아 있으면 세션이 다시 움직일 수 있습니다. pi의 `agent_settled`와 이름이 다릅니다.
4. **종료는 표준 입력을 닫아서 합니다.** 강제 종료가 필요 없습니다.

```python
resp, pre_events = self.request("prompt", req_id=req_id, timeout=timeout, message=message)
events = list(pre_events)
settled: dict[str, Any] | None = next(
    (e for e in events if e.get("type") == "session_settled"),
    None,
)
```

RPC의 `bash` 명령은 모델 없이 셸을 실행합니다. 출력은 다음 프롬프트의 컨텍스트에 들어가므로, 모델이 볼 필요가 없으면 `"excludeFromContext": true`를 붙입니다. `new_session`은 프로세스를 다시 띄우지 않고 새 대화를 엽니다.

> **함정 — 확장이 띄운 확인 창에서 멈춥니다**: `--mode rpc`에서는 `ctx.hasUI`가 `true`라서 확장이 사용자에게 질문을 보낼 수 있습니다. 답할 사람이 없는 봇이라면 `--no-ui`를 붙이세요.

---

## Skill, MCP, Extension 중 무엇으로 만들까 (`OMP-33`)

같은 릴리스 점검(버전 형식, 변경 이력, 테스트, 비밀값)을 네 방식으로 만들어 비교했습니다. 판정 JSON은 네 방식이 모두 같았습니다.

| 방식 | 모델에 노출된 도구 | `tools` 크기 | 시스템 프롬프트 |
|---|---:|---:|---:|
| Skill + `bash` 스크립트 | 16 | 29,142 B | 3,841 토큰 |
| MCP 직접 노출 (`tools.commands: false`) | 21 | 30,849 B | 3,865 토큰 |
| MCP 기본값 (`tools.commands: true`) | 11 | 21,384 B | 측정 안 함 |
| Extension | 17 | 29,526 B | 3,810 토큰 |
| 내장 `eval` Python 셀 | 16 | 29,142 B | 측정 안 함 |

- **도구 다섯 개 규모에서는 크기 차이가 작습니다.** Skill과 MCP 직접 노출의 차이는 1,707 B입니다. 이 정도면 비용보다 관리 방식을 보고 고르세요.
- **가장 큰 차이는 `tools.commands`에서 나옵니다.** 다만 기본값에서는 자주 쓰지 않는 내장 도구도 함께 명령으로 옮겨지므로, 줄어든 크기가 모두 MCP 몫은 아닙니다. 나머지 행은 비교를 위해 `false`로 쟀습니다.
- **예제 로그의 턴 수는 모델 성능이 아닙니다.** 응답을 미리 정한 `FakeLLM`으로 실행했기 때문입니다. `eval`이 2턴인 것은 두 릴리스를 한 셀에서 처리하도록 시나리오를 짰다는 뜻입니다.

| 이런 상황이라면 | 추천 |
|---|---|
| 절차와 스크립트가 이미 있고, 누구나 고칠 수 있어야 한다 | Skill |
| 인증이 필요한 사내 시스템이거나 다른 도구와도 공유한다 | MCP |
| 호출을 막거나 결과를 가려야 하고, 세션 상태가 필요하다 | Extension |
| 한 번 하고 말 집계나 여러 건 일괄 처리다 | `eval` |

판정 로직을 어디서나 부를 수 있는 스크립트로 먼저 만들면, 방식을 바꿔도 다시 짤 필요가 없습니다.

---

## 종합: CI/PR 감사 파이프라인 (`OMP-10` · `OMP-34`)

OMP-10은 개발자용 기본 구성입니다. `config.yml`, TTSR 규칙, 스킬, MCP, 확장을 하나씩 얹습니다. OMP-34는 여기에 CI에서 필요한 것을 더합니다.

| 단계 | 장치 | 맡은 일 |
|---|---|---|
| 1 | `omp ttsr scan --json pr_fixture` | 모델 없이 `eval()` 호출 검색. 주석과 문자열은 무시 |
| 2 | `--config ci-overlay.yml` | CI에서만 `bashInterceptor`를 켬 |
| 3 | `--only-mcp pr_ci` | 배포용 `deploy_ops` 서버는 아예 불러오지 않음 |
| 4 | `ci-audit-guard.ts` | `.env` 읽기 차단, 도구 결과의 비밀값 가리기, 감사 로그 |
| 5 | `bash.gitGuard` | `git reset --hard` 차단 |
| 6 | `--output-schema` | 판정을 정해진 JSON으로 받음 |
| 7 | `--session-dir`와 `--export` | 전체 기록과 HTML 보고서를 증거로 보관 |

```bash
omp ttsr scan --json pr_fixture
omp -p --mode json --session-dir ./ci-sessions --config ci-overlay.yml \
    --only-mcp pr_ci -e extensions/ci-audit-guard.ts \
    --output-schema pr-verdict.schema.json --output-schema-mode strict \
    "PR #42를 감사하고 최종 판정을 yield로 제출하세요"
omp --export ./ci-sessions/*.jsonl ./ci-pr-42-audit-report.html
```

예제는 일부러 위험한 행동을 시키고 모두 막히는지 봅니다. `read .env`는 확장이, `cat .env.example`은 `bashInterceptor`가, `git reset --hard`는 `gitGuard`가 막습니다. CI 로그에 심어 둔 비밀값은 모델 요청, 세션 파일, HTML 보고서 어디에도 원문이 없습니다.

실제 CI에 옮길 때는 세 가지를 더하세요. 1번과 2번까지 넣은 전체 명령은 [OMP-34 README](../../../examples/omp/34-combined-ci-pr-audit-platform/README.md)에 있습니다.

1. `omp ttsr scan`은 위반을 찾아도 종료 코드가 0입니다(실험). JSON의 `summary.totalMatches`가 0보다 크면 실패시키는 단계를 넣으세요.
2. 앞 절의 `jq` 예시로 `verdict`를 꺼내 `pass`가 아니면 실패시키세요.
3. 외부 기여자의 PR이라면 `-e` 대신 `--trusted-extension <절대 경로>`를 써서, PR에 든 확장이 실행되지 않게 하세요. 프로젝트의 `mcp.json`, 스킬, 규칙도 PR이 바꿀 수 있는 입력입니다.

---

## 모델 없이 진단하는 명령

```bash
omp config list --json                      # 최종 적용된 설정 값
omp render-system -p                        # 모델이 받을 시스템 프롬프트
omp render-system --tool-prompts            # 등록된 도구와 설명
omp ttsr list --json                        # 불러온 규칙
omp ttsr test --source tool --tool bash "git push --force"
omp plugin doctor --json                    # 플러그인 상태
omp read omp://approval-mode.md             # 바이너리에 든 공식 문서
```

내장 문서는 설치한 버전과 함께 배포됩니다. 인터넷의 설명과 다르면 이쪽을 먼저 믿으세요.

---

## 증상 → 원인 → 해결

### 설정·모델·도구

| 증상 | 원인 | 해결 | 예제 |
|---|---|---|---|
| `--profile`을 주면 `PI_CODING_AGENT_DIR`이 무시됨 | 프로필이 우선 | 테스트에서는 `HOME`까지 임시 폴더로 바꿈 | 15 |
| 프로젝트 값이 `omp config set`으로 안 바뀜 | `set`은 전역 파일에 기록 | `.omp/config.yml`을 직접 수정 | 15 |
| `Model preset … is malformed` | 역할을 `modelRoles:` 아래에 두지 않음 | 한 단계 안으로 옮김 | 16 |
| 프리셋의 추론 강도가 안 먹음 | 키 이름이 다름 | `defaultThinkingLevel` 사용 | 16 |
| 갑자기 종료 코드 3 | `session.maxCost`가 설정에 있음 | 상한과 모델 단가 확인 | 16 |
| `Built-in tools unavailable …`, 종료 코드 2 | `ast_grep`, `checkpoint`는 기본 꺼짐 | `astGrep.enabled`, `checkpoint.enabled` | 17, 19 |
| `ast_edit` 뒤에도 파일이 그대로 | 제안 상태로 대기 | `resolve`로 적용, `reject`로 폐기 | 17 |
| `eval`에서 `get_ipython()` 실패 | IPython이 아닌 일반 Python | 표준 Python으로 작성 | 18 |
| 내보낸 HTML에서 문자열 검색이 안 됨 | 내용이 base64로 들어 있음 | `session-data` 태그를 디코딩 | 19 |

### 규칙(TTSR)

| 증상 | 원인 | 해결 | 예제 |
|---|---|---|---|
| `astCondition` 규칙이 테스트에서 안 걸림 | 언어를 확장자로 추론 | `--source tool --path src/app.ts` 추가 | 11, 20 |
| 위반했는데 명령이 이미 실행됨 | `interruptMode`가 `never`나 `prose-only` | `always` 또는 `tool-only` | 21 |
| 스캔에 우리 규칙 말고 다른 것도 나옴 | 내장 규칙 26종이 함께 켜짐 | `ttsr.builtinRules: false` | 20 |

### 스킬·MCP

| 증상 | 원인 | 해결 | 예제 |
|---|---|---|---|
| 스킬이 있는데 모델이 쓰지 않음 | `description`에 사용자의 표현이 없음 | 요청 문구를 설명에 넣음 | 23 |
| 스크립트 종료 코드 1을 실패로 오해 | 계약을 본문에 적지 않음 | 코드별 의미를 `SKILL.md`에 기록 | 23 |
| 요청의 `tools`에 `mcp__*`가 없음 | `tools.commands` 기본값이 `true` | 정상. 직접 노출하려면 `false` | 24, 33 |
| CI에서만 MCP 도구가 가끔 빠짐 | 탐색 대기 250ms, 서버 공유 | `mcp.startupTimeoutMs`, `mcp.shared: false` | 24 |
| 원격 서버 하나만 안 보임 | 401 등으로 그 서버만 제외 | 토큰 확인. 다른 서버는 정상 | 24 |

### 확장·에이전트·Git

| 증상 | 원인 | 해결 | 예제 |
|---|---|---|---|
| 확장 플래그가 늘 기본값 | 함수 본문에서 `getFlag` 호출 | `session_start` 이후에 읽음 | 25, 28 |
| `getContextBreakdown()`이 `{}` | `await` 누락 | `await` 추가 | 26 |
| `edit`이 경로 가드를 통과 | 경로가 패치 문자열 안에 있음 | `@@:open` 줄을 파싱 | 27 |
| `--trusted-extension` 실행이 바로 종료 | 상대 경로이거나 `-e`와 함께 씀 | 절대 경로로 단독 사용 | 28, 32 |
| 플러그인 도구만 안 보임 | `--no-extensions`가 함께 끔 | 플래그 제거 | 32 |
| `git stash`가 거부됨 | 메인 체크아웃의 `gitGuard` | 워크트리에서 작업 | 22, 31 |
| `worktree.base`가 무시됨 | 상대 경로 | 절대 경로나 `~/` | 31 |
| 실수로 `reset --hard`를 실행함 | 워크트리에서는 허용 | `refs/omp/discarded`에서 복구 | 31 |

### 자동화

| 증상 | 원인 | 해결 | 예제 |
|---|---|---|---|
| 종료 코드 4 | 스키마에 맞는 제출 없이 끝남 | 프롬프트에 `yield` 제출을 명시 | 09, 34 |
| RPC가 끝나지 않는 것처럼 보임 | `agent_settled`를 기다림 | `session_settled`로 변경 | 29 |
| RPC의 셸 출력이 모델에게 보임 | 기본적으로 컨텍스트에 포함 | `excludeFromContext: true` | 29 |

---

## 도입 점검표

**첫날**
- [ ] `tools.approvalMode`를 정했습니다. 기본값 `yolo`를 유지한다면 이유를 적어 두었습니다.
- [ ] `bash`와 `eval`의 정책을 함께 정했습니다.
- [ ] 민감한 폴더를 `tools.restrictedFolders`에 넣었습니다.
- [ ] `bash.gitGuard: true`를 켰습니다.

**팀에 배포하기 전**
- [ ] `.omp/`의 확장과 `mcp.json`을 코드 리뷰 대상에 넣었습니다.
- [ ] 차단 규칙마다 막을 명령과 통과할 명령을 테스트합니다.
- [ ] 새 규칙은 관찰 모드로 먼저 돌렸습니다.
- [ ] 도구 결과의 비밀값을 `secrets.enabled: "on"`이나 `tool_result` 훅으로 가립니다.

**CI에 넣기 전**
- [ ] `--only-mcp`와 `--trusted-extension`으로 불러올 것을 고정했습니다.
- [ ] 종료 코드뿐 아니라 판정 값도 검사합니다.
- [ ] `--max-cost`와 `--max-time`으로 상한을 두었습니다.
- [ ] 세션 기록의 보관 위치와 기간을 정했습니다.

---

## 직접 해 보기

```bash
cd examples/omp/34-combined-ci-pr-audit-platform
omp ttsr scan --json pr_fixture      # 어떤 파일이 걸리나요?
python3 check.py                     # 전체 파이프라인 검증

cd ../22-bash-and-tool-interceptors
omp config list --json --config configs/git-guard.yml
```

1. `pr-verdict.schema.json`에 `risk_level`을 추가하고, 값이 빠졌을 때 종료 코드가 어떻게 되는지 보세요.
2. 팀에서 금지하는 명령 하나를 골라 `bash.patterns`와 확장 중 어느 쪽이 맞는지 정하고 구현해 보세요.

---

## 처음으로 돌아가기

- [0장: 구조와 내장 도구](00-architecture-and-tools.md) · [1장: 설정과 모델](01-config-profiles-and-models.md) · [2장: 규칙과 TTSR](02-rules-and-ttsr.md) · [3장: 스킬과 MCP](03-skills-and-mcp.md) · [4장: Extension과 서브에이전트](04-extensions-plugins-and-agents.md)
- [발표자 노트](../presenter-notes.md)
