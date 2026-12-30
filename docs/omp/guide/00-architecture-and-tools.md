# 0. OMP(Oh-My-Pi)의 구조와 내장 도구

이 문서는 **omp 19.8.11**이 어떤 도구를 내장하고 있는지, 그 도구들이 모델에게 어떤 모습으로 전달되는지, 그리고 세션을 어떻게 되감고 옮기는지를 다룹니다.
"직접 검증"이라고 적은 동작은 예제의 `check.py`가 확인한 것이고, 나머지는 바이너리에 들어 있는 공식 문서(`omp://…`)를 출처로 밝혔습니다.

관련 예제: [OMP-02 `render-system`·`toks`](../../../examples/omp/02-render-system-toks/) · [OMP-14 도구 표면 잠금](../../../examples/omp/14-tools-and-approval-controls/) · [OMP-17 `ast_grep`·`ast_edit`](../../../examples/omp/17-ast-grep-and-ast-edit-refactoring/) · [OMP-18 상태 유지형 `eval`](../../../examples/omp/18-eval-stateful-py-js-cells/) · [OMP-19 체크포인트와 세션 이관](../../../examples/omp/19-checkpoint-rewind-and-session-transfer/)

---

## pi에서 출발해 반대 방향으로

OMP는 pi를 포크한 프로젝트입니다. TypeScript 확장 방식과 `PI_`로 시작하는 환경 변수에는 pi의 흔적이 남아 있지만, 설계 방향은 반대입니다. pi는 작은 코어를 주고 나머지를 사용자가 조립하게 합니다. OMP는 IDE에서 쓰던 기능을 처음부터 넣어 두고, 필요 없는 것을 끄게 합니다.

| 주제 | pi 1.11.0 | omp 19.8.11 |
|---|---|---|
| 기본 도구 | 4개(`read`, `bash`, `edit`, `write`) | 최상위 12개 + `bash` 명령으로 붙는 3개 |
| 설정 파일 | `settings.json` | `config.yml`(YAML) |
| 서브에이전트 | 없음. 확장으로 직접 만든다 | `task` 도구와 번들 에이전트 |
| 플랜 모드 | 없음. 확장으로 단계를 나눈다 | 내장(`plan.enabled`, `--plan-yolo`) |

어느 쪽이 낫다기보다 비용을 치르는 시점이 다릅니다. pi는 만들 때 비용이 들고, OMP는 쓸 때 비용이 듭니다. 내장 기능이 많을수록 시스템 프롬프트가 길어지고, 무엇이 켜져 있는지 알아야 할 것도 늘어납니다. 그래서 이 장은 "무엇이 켜져 있는가"와 "그것을 어떻게 확인하는가"부터 시작합니다.

---

## 기본 세션에서 모델이 받는 도구

`omp --help`는 내장 도구를 "기본으로 켜짐"과 "선택"으로 나눠 보여 줍니다. 자주 쓰는 것만 추리면 다음과 같습니다.

| 묶음 | 도구 | 기본값 | 켜고 끄는 키 |
|---|---|---|---|
| 파일·검색 | `read`, `edit`, `write`, `bash`, `grep`, `glob` | 켜짐 | `grep.enabled`, `glob.enabled`, `bash.enabled` |
| 의미 기반 검색 | `find` | 조건부(`auto`) | `find.enabled` |
| 코드 구조 | `lsp`, `ast_edit`, `debug` | 켜짐 | `lsp.enabled`, `astEdit.enabled`, `debug.enabled` |
| 코드 구조 검색 | `ast_grep` | **꺼짐** | `astGrep.enabled` |
| 코드 실행 | `eval`(Python, JS) | 켜짐 | `eval.py`, `eval.js` |
| 진행 관리 | `task`, `wait`, `todo`, `ask` | 켜짐 | `todo.enabled`, `ask.enabled` |
| 웹 | `web_search` | 켜짐 | `web_search.enabled` |
| 대화 되감기 | `checkpoint`, `rewind` | **꺼짐** | `checkpoint.enabled` |
| 원격 저장소 | `github`, `gitlab` | **꺼짐** | `github.enabled`, `gitlab.enabled` |
| 장기 기억 | `retain`, `recall`, `reflect`, `learn` | **꺼짐** | `memory.backend`(기본 `off`) |

`find`는 이름과 달리 파일 이름 검색이 아닙니다. 찾으려는 내용을 문장으로 설명하면 관련 코드 구간을 점수와 함께 돌려주는 도구입니다. 판정 전용 모델(`judge` 역할)이 연결되어 있을 때만 켜지므로, 모델을 따로 붙이지 않은 환경에서는 목록에 보이지 않습니다(공식 문서 `omp://tools/find.md`). 파일 이름으로 찾는 도구는 `glob`입니다.

브라우저와 데스크톱 제어는 별도 도구가 아니라 `eval` 안에서 돌아갑니다. `browser.enabled`는 기본으로 켜져 있고 `computer.enabled`는 꺼져 있습니다.

### 켜져 있어도 전부 최상위 도구는 아닙니다

도구를 켜면 그 설명과 JSON 스키마가 요청마다 함께 나갑니다. OMP는 이 비용을 줄이려고 도구를 두 등급으로 나눕니다. 자주 쓰는 도구는 그대로 `tools` 배열에 넣고, 가끔 쓰는 도구(discoverable)는 `bash` 안에서 쓰는 명령으로 붙입니다. 이 동작을 정하는 키가 `tools.commands`이고 기본값은 `true`입니다.

격리된 빈 환경에서 `omp render-system --tool-prompts`를 실행해 보면 차이가 보입니다.

| `tools.commands` | 최상위 도구 | `ast_edit`·`lsp`·`debug` | MCP 도구 |
|---|---|---|---|
| `true`(기본) | `read`, `bash`, `edit`, `ask`, `eval`, `glob`, `grep`, `task`, `wait`, `todo`, `web_search`, `write` | `bash` 명령 | `bash` 명령 |
| `false` | 위 목록 + `ast_edit`, `lsp`, `debug`, `resolve`, `reject`, `report_issue` | 최상위 | `mcp__<server>_<tool>` |

기본값에서는 시스템 프롬프트에 이름과 한 줄 설명만 실립니다.

```text
- `ast_edit` — Perform AST-aware code edits (SHOULD be preferred for codemods)
- `debug` — Debug a running process with DAP (debugger adapter protocol)
…
Run `<tool-name> --help` before first use.
```

모델은 `bash`에서 `ast_edit --help`를 실행해 사용법을 읽은 뒤 명령처럼 호출합니다. 기억해 둘 점은 세 가지입니다.

- `bash`를 끄면 명령을 실행할 통로가 없으므로 이 방식도 적용되지 않습니다.
- `--tools`로 이름을 직접 지정한 도구는 최상위에 남습니다.
- 명령으로 불러도 승인은 도구마다 따로 판정합니다. `bash.patterns`가 아니라 `tools.approval.<도구>`로 막아야 합니다(공식 문서 `omp://tools/bash.md`, `omp://approval-mode.md`).

MCP 도구가 두 방식에서 각각 어떻게 보이는지는 [3장](03-skills-and-mcp.md)과 [OMP-24](../../../examples/omp/24-mcp-http-dual-servers-and-pitfalls/)에서 비교합니다.

---

## 모델에게 나가는 내용을 직접 보기: `render-system`과 `toks`

에이전트가 이상하게 움직일 때 가장 먼저 볼 것은 실제 시스템 프롬프트입니다. OMP에서는 모델을 호출하지 않고 명령 하나로 볼 수 있습니다.

```bash
cd examples/omp/02-render-system-toks
omp render-system -p | head -n 40     # omp -p가 보내는 시스템 프롬프트
omp render-system --tool bash         # bash 도구의 설명과 스키마만
omp toks AGENTS.md                    # 내장 토크나이저로 토큰 수 계산
```

[OMP-02](../../../examples/omp/02-render-system-toks/)는 `AGENTS.md` 내용이 프롬프트에 들어가는지, `--no-project`를 주면 빠지는지를 직접 검증합니다. 자주 쓰는 옵션은 다음과 같습니다.

| 옵션 | 출력 |
|---|---|
| `-p` | `omp -p`(비대화형)가 보내는 프롬프트. 화면 표시용 안내가 빠진다 |
| `--tool-prompts` | 활성 도구 전체의 설명과 스키마 |
| `--tool <이름>` | 도구 하나만. 여러 번 쓸 수 있다 |
| `--no-project`, `--no-skills`, `--no-rules` | 해당 부분을 뺀 프롬프트. 두 출력을 비교하면 각 부분의 크기를 알 수 있다 |
| `--system-prompt-template <파일>` | 기본 템플릿 대신 지정한 파일로 만든 프롬프트([1장](01-config-profiles-and-models.md)) |

`omp toks`는 네트워크 없이 여러 토크나이저로 한 번에 셉니다. 같은 글이라도 모델에 따라 토큰 수가 꽤 다릅니다. 아래는 OMP-02의 짧은 한글·영문 `AGENTS.md`(104바이트)를 센 결과입니다.

```text
encoding          models                           tokens  chars/tok  vs o200k
o200k_base        GPT-4o · o1 · GPT-5+                 29       2.41         —
claude-v3         Claude 3 … Opus 4.6                  45       1.56    +55.2%
claude-v5         Opus 5+                              55       1.27    +89.7%
qwen3             Qwen 3.5+                            30       2.33     +3.4%
…
```

두 명령을 쓸 때 걸리기 쉬운 부분이 있습니다.

- `omp toks`의 인자는 파일 경로이거나, 그런 파일이 없으면 글자 그대로의 텍스트입니다. `… | omp toks -`처럼 파이프로 넘기면 `-` 한 글자를 셉니다. 먼저 파일로 저장하고, 여러 파일은 한 번에 하나씩 세세요.
- `omp render-system --tool ast_edit`는 기본 설정에서 `Error: no active tool named ast_edit`로 끝납니다. 앞에서 본 것처럼 `ast_edit`가 최상위 도구가 아니기 때문입니다. 스키마를 보고 싶다면 `tools.commands: false`를 담은 설정 파일을 `PI_CONFIG_FILES`로 얹어 실행합니다.

---

## 내장 문서와 내부 URI

바이너리에는 공식 문서 136개가 들어 있습니다. 버전이 맞는 문서를 인터넷 없이 읽을 수 있어서, 블로그 글보다 먼저 볼 만합니다.

```bash
omp read omp://                      # 문서 목록
omp read omp://approval-mode.md      # 승인 모드
omp read omp://prewalk.md:1-6        # 줄 범위 지정
```

`omp://`처럼 `이름://`으로 시작하는 주소가 내부 URI입니다. 사람이 쓰는 `omp read`와 모델이 쓰는 `read` 도구가 같은 주소를 이해합니다. 공식 문서(`omp://tools/read.md`)에 나온 것 중 자주 쓰는 것만 추렸습니다.

| 주소 | 내용 |
|---|---|
| `omp://<문서>.md` | 내장 공식 문서 |
| `skill://<이름>` | 스킬 본문 |
| `rule://<이름>` | 규칙 본문 |
| `agent://<id>` | 서브에이전트의 최근 결과 |
| `proc://<id>` | 백그라운드 작업의 상태와 출력 |
| `local://<이름>` | 세션이 함께 쓰는 파일(플랜, 잘린 긴 출력 등) |
| `help://<도구>/<주제>` | 도구별 상세 도움말 |
| `mcp://<uri>` | MCP 리소스 |
| `issue://<번호>`, `pr://<번호>` | GitHub 이슈와 PR |

이 규약 덕분에 시스템 프롬프트에는 주소만 적고, 긴 본문은 필요할 때 읽게 할 수 있습니다. 스킬과 규칙이 목록만 노출되는 것도 같은 원리입니다.

---

## 도구 표면 잠그기: `--no-tools --tools`

읽기 전용 리뷰나 CI 작업이라면 도구를 허용 목록으로 고정하는 편이 안전합니다. `--no-tools`는 "도구 없음"이 아니라 `--tools`에 적은 내장 도구만 허용하고 MCP, LSP, 확장, 사용자 정의 도구, 메모리를 불러오지 않는다는 뜻입니다.

```bash
omp -p --no-tools --tools read,grep "src/ 아래의 오류 처리 누락을 찾아줘"
```

[OMP-14](../../../examples/omp/14-tools-and-approval-controls/)는 이 조합으로 실행했을 때 모델에게 나간 도구가 정확히 `grep`, `read` 두 개인지 요청 본문으로 확인합니다.

| 하고 싶은 일 | 방법 |
|---|---|
| 이번 실행에서 쓸 도구만 고르기 | `--tools read,grep,bash` |
| 확장과 MCP까지 모두 빼고 고정하기 | `--no-tools --tools read,grep` |
| 프로젝트 전체에서 도구 하나 끄기 | `.omp/config.yml`에 `web_search.enabled: false` 등 |
| 도구는 두고 실행 전에 승인받기 | `tools.approvalMode`, `tools.approval`([5장](05-security-and-troubleshooting.md)) |

꺼져 있는 도구를 `--tools`로 요청하면 조용히 빠지지 않고 세션이 시작되지 않습니다. 종료 코드는 `2`이고, 어떤 도구가 문제인지 메시지에 나옵니다.

```text
Error: Built-in tools unavailable in this session: ast_grep
```

### `bash`만 막으면 `eval`로 셸이 실행됩니다

`tools.approval.bash: deny`는 `bash` 도구에만 적용됩니다. `eval`의 Python 셀에서 `subprocess.run("…", shell=True)`를 부르면 같은 명령이 그대로 실행됩니다. 이 문서를 쓰면서 격리된 환경에서 확인한 결과입니다.

| 설정 | `bash`로 실행 | `eval`에서 셸 실행 |
|---|---|---|
| `tools.approval.bash: deny` | 막힘 | **실행됨** |
| 위 설정 + `tools.approval.eval: deny` | 막힘 | 막힘 |
| `--no-tools --tools read,grep` | 도구 없음 | 도구 없음 |

셸을 쓰지 못하게 하려면 두 도구를 함께 막아야 합니다.

```yaml
tools:
  approval:
    bash: deny
    eval: deny
```

무엇이 우회로가 될지 하나씩 따지기 어렵다면, 거부 목록보다 `--no-tools --tools …`처럼 허용할 도구만 적는 편이 확실합니다.

---

## `ast_grep`과 `ast_edit`: 글자가 아니라 구조로 찾고 고치기

함수 이름을 바꿀 때 `sed`를 쓰면 주석과 문자열까지 바뀝니다. OMP는 Tree-sitter(소스를 구문 트리로 바꿔 주는 파서)를 이용해 실제 코드만 골라내는 도구를 두 개 제공합니다.

| 도구 | 필수 인자 | 선택 인자 | 하는 일 |
|---|---|---|---|
| `ast_grep` | `pat` | `path`, `lang`, `skip` | 패턴과 구조가 같은 코드를 찾는다 |
| `ast_edit` | `ops: [{pat, out}]`, `paths: […]` | 없음 | 바꿀 내용을 미리보기로 준비한다 |
| `resolve` | `reason` | 없음 | 준비한 변경을 파일에 쓴다 |
| `reject` | `reason` | 없음 | 준비한 변경을 버린다 |

`ast_grep`은 기본으로 꺼져 있으니 프로젝트 설정에서 켭니다.

```yaml
# examples/omp/17-ast-grep-and-ast-edit-refactoring/.omp/config.yml
astGrep:
  enabled: true
astEdit:
  enabled: true
```

패턴에서 `$NAME`은 노드 하나, `$$$NAME`은 0개 이상의 노드에 대응합니다. 이름은 대문자여야 하고, 토큰의 일부(`prefix$VAR`)에는 쓸 수 없습니다. OMP-17이 사용하는 파일에는 진짜 호출과 함정이 섞여 있습니다.

```python
# legacy_charge(comment_user, 999) -- 주석 안의 구 호출은 AST 매칭에서 제외되어야 함
DOC_HINT = "Do not call legacy_charge(doc_user, 0) directly"
…
def process_batch(primary_user: str, bonus: int) -> list[dict[str, object]]:
    first = legacy_charge(primary_user, 1500)
    second = legacy_charge("guest", 200 + bonus)
    return [first, second]
```

여기에 아래 인자로 `ast_edit`를 호출합니다.

```json
{
  "ops": [{"pat": "legacy_charge($USER, $AMT)", "out": "charge_v2(user=$USER, amount=$AMT)"}],
  "paths": ["billing.py"]
}
```

이 시점에는 파일이 바뀌지 않습니다. 결과는 `Staged as a proposal — files NOT modified yet.`로 시작하고 바뀔 줄을 보여 줍니다. 모델이 내용을 확인한 뒤 `resolve`를 부르면 그때 파일에 쓰고, `reject`를 부르면 버립니다.

```text
ast_edit ──▶ 미리보기(파일 그대로) ──┬─ resolve(reason) ──▶ Applied 2 replacements in 1 file.
                                     └─ reject(reason)  ──▶ Discarded: …
```

[OMP-17](../../../examples/omp/17-ast-grep-and-ast-edit-refactoring/)이 직접 검증한 결과입니다.

- 실제 호출 두 곳만 바뀌고 주석, 문자열, `def legacy_charge(…)` 선언은 그대로입니다.
- `reject`한 뒤의 파일은 원본과 바이트까지 같습니다.
- `resolve`와 `reject`는 따로 적지 않아도 `ast_edit`와 함께 노출됩니다.
- 일치하는 코드가 없으면 `No matches found`, `No replacements made`가 돌아오고 오류는 아닙니다.

인자 이름이 서로 다르다는 점에 주의하세요. `ast_grep`은 문자열 `path` 하나를, `ast_edit`는 배열 `paths`를 받습니다.

---

## `eval`: 상태가 이어지는 Python과 JS 셀

`eval`은 노트북의 셀처럼 동작합니다. 한 번 정의한 변수와 함수가 다음 호출에도 남아 있어서, 큰 파일을 한 번만 읽고 여러 턴에 걸쳐 분석할 수 있습니다. 인자는 `language`(`py` 또는 `js`), `code`, `title`, `timeout`, `reset`입니다.

[OMP-18](../../../examples/omp/18-eval-stateful-py-js-cells/)은 셀을 여러 턴으로 나눠 실행합니다. 첫 셀에서 CSV를 읽고 함수를 만들어 둡니다.

```python
import csv
with open("metrics.csv", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
totals = {"count": len(rows), "sum_ms": sum(int(r["latency_ms"]) for r in rows)}
def record_sample(ms: int) -> dict:
    totals["count"] += 1
    totals["sum_ms"] += ms
    return dict(totals)
print("PY_INIT", totals["count"], totals["sum_ms"])
```

다음 턴의 셀은 앞에서 만든 이름을 그대로 씁니다.

```python
updated = record_sample(50)
print("PY_MUTATED", updated["count"], updated["sum_ms"])
```

| 턴 | 셀 | 결과(건수 / 합계) |
|---|---|---|
| 1 | CSV 읽기 | 25 / 759 |
| 2 | `record_sample(50)` | 26 / 809 |
| 3 | `1 / 0` | 오류. `[exit code 1]` |
| 4 | `record_sample(25)` | 27 / 834. 오류가 나도 상태는 남아 있다 |

| 항목 | `py` | `js` |
|---|---|---|
| 실행 환경 | 유지되는 Python 프로세스 | 유지되는 Bun 런타임 |
| 상태를 남기는 방법 | 최상위 변수, 함수, import | `var` 또는 `globalThis` |
| `reset: true` | Python 상태만 지운다 | JS 상태만 지운다 |

- Python 쪽은 IPython이 아닙니다. 설정 설명에는 "IPython kernel"이라고 적혀 있지만 `get_ipython()`, `obj?`, `%matplotlib`는 쓸 수 없습니다. `%pip install`처럼 일부 명령만 변환해 줍니다.
- `eval`은 셸 명령도 실행할 수 있습니다. `bash`에 건 제한은 여기까지 미치지 않으므로 [앞 절](#bash만-막으면-eval로-셸이-실행됩니다)처럼 따로 막아야 합니다.
- 기본 제한 시간은 30초입니다. 오래 걸리는 셀은 `timeout`을 늘립니다(공식 문서 `omp://tools/eval.md`).
- 세션을 새 프로세스에서 이어 열면 대화는 돌아오지만 변수는 돌아오지 않습니다. 다시 만들 수 있도록 준비 코드를 파일로 두고 `%load ./analysis.py`로 불러오는 방법이 있습니다.

### `omp read`: 같은 읽기 규칙을 터미널에서

`omp read`는 모델이 쓰는 `read` 도구와 같은 주소 규칙을 터미널에서 쓰게 해 줍니다. 큰 파일의 일부만 모델에게 읽히는 방법을 미리 시험해 볼 때 유용합니다.

| 쓰는 법 | 결과 |
|---|---|
| `omp read metrics.csv:10-12` | 줄 범위. 앞뒤 몇 줄을 더 보여 준다 |
| `omp read app.log:-50` | 마지막 50줄 |
| `omp read main.py:raw` | 요약과 줄 번호 없이 원문 그대로 |
| `omp read 'orders.json?q=<jq 식>'` | 내장 jq로 필요한 값만 |
| `omp read release.zip:docs/README.md` | 압축 파일 안의 파일 |
| `omp read app.sqlite:users:42` | SQLite 테이블의 한 행 |
| `omp read fixtures` | 디렉터리 목록 |

```console
$ omp read 'fixtures/orders.json?q=[.[] | select(.status=="paid") | .customer]'
[
  "alice",
  "carol",
  "erin"
]
```

줄 범위, jq, 디렉터리는 OMP-18이 직접 검증했고 나머지는 공식 문서(`omp://tools/read.md`) 기준입니다. `:10-12`를 요청하면 9~15행이 나온다는 점도 알아 두면 당황하지 않습니다.

---

## `checkpoint`와 `rewind`: 탐색 과정은 버리고 결론만 남기기

원인을 찾느라 로그를 수천 줄 읽고 나면, 결론은 한 줄인데 로그는 끝까지 컨텍스트에 남습니다. `checkpoint`는 탐색을 시작하기 전 위치를 표시하고, `rewind`는 그 위치로 대화를 되돌리면서 보고서만 남깁니다.

```yaml
# examples/omp/19-checkpoint-rewind-and-session-transfer/.omp/config.yml
checkpoint:
  enabled: true
```

```text
checkpoint(goal) ──▶ read(로그) ──▶ … ──▶ rewind(report)
      └───────────── 이 구간의 메시지가 빠지고 report만 남는다 ─────────────┘
```

[OMP-19](../../../examples/omp/19-checkpoint-rewind-and-session-transfer/)에서는 탐색 중 6개였던 메시지가 되감은 뒤 4개로 줄었습니다. 로그 원문은 다음 요청에서 사라졌고, 보고서의 `ROOT_CAUSE_CODE=…`는 남았습니다.

- **되돌아가는 것은 대화뿐입니다.** 파일, git 상태, 실행한 명령의 결과는 되돌리지 않습니다(공식 문서 `omp://tools/rewind.md`). 파일 복구 수단으로 쓰면 안 됩니다.
- 버린 구간도 세션 파일에는 남아 있습니다. 활성 가지에서 빠질 뿐입니다.
- 체크포인트는 한 번에 하나만 열 수 있습니다. 겹쳐 열면 `Checkpoint already active.`, 연 적이 없는데 되감으면 `No active checkpoint.`가 돌아옵니다.
- 체크포인트를 연 채로 턴을 끝내려 하면, OMP가 `rewind`를 먼저 부르라고 모델에게 알립니다.

보고서는 다음 턴이 의지할 유일한 근거입니다. 결론만 적지 말고 근거가 된 파일과 줄, 확인하지 못한 부분까지 쓰도록 지시하세요.

---

## 세션 이어가기, 나누기, 옮기기

세션은 `~/.omp/agent/sessions/<작업 폴더>/` 아래에 JSONL 파일로 쌓입니다. 이 파일을 다루는 방법이 명령마다 다릅니다.

| 하고 싶은 일 | 명령 | 파일 변화 |
|---|---|---|
| 정해 둔 ID로 시작 | `omp --session-id <uuid>` | 새 파일 |
| 직전 세션 이어가기 | `omp --continue` | 같은 파일에 추가 |
| 골라서 이어가기 | `omp --resume [ID]` | 같은 파일에 추가 |
| 끊긴 턴과 서브에이전트까지 이어서 끝내기 | `omp --restore [ID]` | 같은 파일에 추가 |
| 원본을 두고 다른 방향으로 시도 | `omp --fork <ID>` | 새 파일 하나 |
| 사람이 볼 HTML 만들기 | `omp --export <세션.jsonl> out.html` | 세션은 그대로 |

### 다른 컴퓨터로 옮기기

`omp session`은 진행 중이던 대화를 다른 컴퓨터에서 이어 가게 해 줍니다. OMP-19는 에이전트 폴더를 두 개로 나눠 이 과정을 끝까지 확인합니다.

```bash
# 보내는 쪽
omp session pack <세션.jsonl> handoff.tar        # 산출물과 이미지까지 묶는다
omp session moved <세션.jsonl> --to cloud        # 이 사본은 떠났다고 표시한다

# 받는 쪽
omp session unpack handoff.tar --cwd ~/src/project   # 복원한 파일 경로를 출력한다
omp --resume <세션 ID>
```

`moved`는 두 곳에서 같은 세션을 이어 쓰는 사고를 막습니다. 표시를 남긴 뒤 원래 컴퓨터에서 그 세션을 다시 열면, 원본에 덧쓰지 않고 자동으로 새 세션으로 갈라집니다.

```bash
omp session lease --json -- <ID> <ID>   # 실행 중인 omp가 쓰고 있는 세션인지 조회
```

- **같은 에이전트 폴더에서 `pack` 다음에 `unpack`을 하면 원본이 교체됩니다.** `Replaced the local copy of this session`이 출력되고 파일이 새 위치로 옮겨집니다. 이관을 연습할 때는 `PI_CODING_AGENT_DIR`를 나누세요.
- 내보낸 HTML 안의 대화는 base64로 들어 있어서 `grep`으로 찾을 수 없습니다. `<script id="session-data">`의 내용을 디코딩해야 합니다.
- HTML과 tar에는 대화 원문이 들어갑니다. 버그 신고용으로 내용을 가린 사본이 필요하면 `omp anonymize`를 씁니다. 외부에 올리기 전에는 결과를 직접 확인하세요.

---

## 처음 쓸 때 자주 막히는 부분

| 증상 | 원인 | 해결 |
|---|---|---|
| `Built-in tools unavailable in this session: …`, 종료 코드 2 | 기본으로 꺼진 도구를 `--tools`로 요청 | 해당 `*.enabled`를 켠다 |
| `ast_edit`를 쓴 뒤에도 파일이 그대로 | 미리보기 상태 | `resolve`까지 호출됐는지 본다 |
| MCP 도구가 `tools` 배열에 없음 | `tools.commands: true`로 `bash` 명령이 됨 | 정상. 최상위로 올리려면 `false` |
| 되감았는데 파일이 그대로 | `rewind`는 대화만 되돌림 | 파일은 git으로 되돌린다 |
| 다음 셀에서 JS 변수가 없다고 나옴 | 최상위 `const`, `let`으로 선언 | `var`나 `globalThis`에 둔다 |

---

## 직접 해 보기

모델 연결 없이 5분 안에 해 볼 수 있습니다. 예제의 `check.py`는 임시 폴더에서 실행되므로 `~/.omp`를 건드리지 않습니다.

```bash
cd examples/omp/02-render-system-toks
omp render-system -p > /tmp/prompt.txt && omp toks /tmp/prompt.txt
omp render-system --tool-prompts | grep '^# Tool'     # 최상위 도구 목록

cd ../17-ast-grep-and-ast-edit-refactoring && python3 check.py
cd ../19-checkpoint-rewind-and-session-transfer && python3 check.py
```

첫 명령으로 여러분의 프로젝트에서 시스템 프롬프트가 몇 토큰인지 재 보세요. 규칙이나 스킬을 추가할 때마다 같은 명령으로 비교하면, 무엇이 비용을 늘리는지 바로 알 수 있습니다.

---

## 다음 단계

- [1장: 설정 계층, 프로필, 모델 역할](01-config-profiles-and-models.md) — `config.yml`이 합쳐지는 순서, 모델 역할과 프리셋, 비용 상한
- [2장: Rules와 TTSR](02-rules-and-ttsr.md) — 출력 도중에 끼어드는 규칙을 만들고 시험하는 방법
- [5장: 보안과 문제 해결](05-security-and-troubleshooting.md) — 승인 모드, 인터셉터, 제한 폴더
