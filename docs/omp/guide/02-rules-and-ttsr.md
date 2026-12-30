# 2. Rules와 TTSR: 출력 도중에 끼어드는 규칙

이 문서는 **omp 19.8.11**의 규칙 파일(`.omp/rules/*.md`)과 TTSR(Time-Traveling Stream Rules)을 다룹니다. TTSR은 모델의 출력을 지켜보다가 금지한 내용이 나오면 그 자리에서 멈추고, 규칙을 알려 준 뒤 다시 쓰게 하는 기능입니다.
"직접 검증"이라고 적은 동작은 예제의 `check.py`가 확인한 것이고, 나머지는 내장 공식 문서(`omp://ttsr-injection-lifecycle.md`, `omp://rulebook-matching-pipeline.md`) 기준입니다.

관련 예제: [OMP-03 정규식 규칙](../../../examples/omp/03-ttsr-regex-guard/) · [OMP-04 에이전트별 규칙과 스캔](../../../examples/omp/04-ttsr-agent-and-scan/) · [OMP-11 `astCondition` 입문](../../../examples/omp/11-ttsr-ast-condition/) · [OMP-20 여러 언어의 AST 규칙 모음](../../../examples/omp/20-ttsr-multilang-ast-catalog/) · [OMP-21 감시 대상, 범위, 실시간 동작](../../../examples/omp/21-ttsr-sources-globs-and-live-stream/)

---

## 규칙을 전달하는 세 가지 방법

`AGENTS.md`에 "`any`를 쓰지 마세요"라고 적어도, 대화가 길어지면 모델은 그 문장을 놓칩니다. 규칙을 더 많이 적을수록 매 요청의 비용은 늘고 한 줄 한 줄의 무게는 줄어듭니다. TTSR은 순서를 바꿉니다. 평소에는 아무것도 보내지 않다가, 어긴 순간에 해당 규칙 하나만 보여 줍니다.

팀 규칙은 저장소의 `.omp/rules/`에, 개인 규칙은 `~/.omp/agent/rules/`에 둡니다. 다른 에이전트와 함께 쓰는 `.agents/rules/`도 읽습니다. 같은 폴더의 파일이라도 프론트매터(파일 맨 위 `---` 사이의 설정)에 따라 세 가지로 나뉩니다.

| 종류 | 조건 | 모델에게 보이는 방식 |
|---|---|---|
| TTSR 규칙 | `condition`, `astCondition`, `question` 중 하나가 있다 | 평소에는 보이지 않는다. 어겼을 때 본문이 들어간다 |
| 항상 적용 | `alwaysApply: true` | 본문 전체가 시스템 프롬프트에 들어간다 |
| 규칙 목록 | `description`만 있다 | 이름과 설명만 보인다. 본문은 `rule://<이름>`으로 읽는다 |

셋 중 어디에도 해당하지 않는 규칙은 모델에게 전달되지 않습니다. 조건 없이 본문만 쓰고 `description`을 빼먹은 경우가 그렇습니다. TTSR 규칙은 `omp ttsr list`로, 나머지 둘은 `omp render-system`으로 들어갔는지 확인합니다.

---

## 규칙 하나 만들기

[OMP-03](../../../examples/omp/03-ttsr-regex-guard/)의 규칙입니다. 이름은 파일 이름(`no-force-push`)을 따릅니다.

```markdown
---
description: Block git push --force in bash tool calls
condition:
  - 'git push.*--force(?!-with-lease)'
scope: tool:bash
---
`git push --force`는 금지입니다. 공유 브랜치 이력을 보호하려면 반드시 `--force-with-lease`를 사용하세요.
```

본문은 규칙을 어긴 모델이 읽을 안내문입니다. "금지"로 끝내지 말고 대신 무엇을 해야 하는지까지 적어야 다음 시도에서 바로 고칩니다.

모델 없이 시험할 수 있습니다.

```console
$ omp ttsr test --source tool --tool bash "git push origin main --force"
TTSR test — source=tool:bash agent=main snippet=28b
  "git push origin main --force"

Triggered (1)
  ✓ no-force-push  condition: /git push.*--force(?!-with-lease)/ [native]

$ omp ttsr test --source tool --tool bash "git push origin main --force-with-lease"
…
No rules triggered. (evaluated 28)
```

규칙은 걸려야 할 예와 걸리면 안 되는 예를 함께 시험해야 합니다. 두 번째 명령이 없다면 `--force-with-lease`까지 막는 규칙을 만들고도 모를 수 있습니다.

---

## 규칙을 어기면 일어나는 일

팀 규칙의 기본 동작은 "중단하고 다시 쓰기"입니다.

```text
모델 출력 ──▶ 감시(글, 도구 인자) ──▶ 규칙과 일치
                                          │
                  ① 출력을 멈춘다. 도구 호출이었다면 실행하지 않는다
                  ② 쓰던 내용을 대화에서 뺀다 (contextMode: discard)
                  ③ 규칙 본문을 <system-interrupt>로 넣는다
                  ④ 같은 턴을 다시 요청한다
                                          │
모델 출력 ◀───────────────────────────────┘
```

모델이 받는 안내는 이런 모양입니다.

```xml
<system-interrupt reason="rule_violation" rule="no-text-placeholder" path="…">
…
최종 응답 텍스트에 `TODO_PLACEHOLDER` 또는 `TBD_LATER` 같은 미완성 자리표시자를 남기지 마세요.
구체적인 답이나 확인된 사실만 작성하세요.
</system-interrupt>
```

[OMP-21](../../../examples/omp/21-ttsr-sources-globs-and-live-stream/)은 가짜 모델에게 일부러 어기게 하고, 두 번째 요청에 이 안내가 들어 있는지와 어긴 출력이 빠졌는지를 확인합니다. `bash` 명령이 걸린 경우에는 명령이 한 번도 실행되지 않았습니다.

이 과정을 이해하면 두 가지가 분명해집니다.

- 규칙은 평소에 토큰을 쓰지 않지만, 어길 때마다 요청이 한 번 더 나갑니다. 자주 걸리는 규칙이라면 `alwaysApply`나 `AGENTS.md`로 미리 알려 주는 편이 쌉니다.
- TTSR은 모델의 습관을 고치는 장치이지 보안 경계가 아닙니다. 기본값에서는 한 세션에 한 번만 끼어들기 때문입니다. 꼭 막아야 하는 명령은 [마지막 절](#ttsr-확장-인터셉터-중-무엇을-쓸까)의 다른 방법을 씁니다.

---

## 프론트매터 필드

| 필드 | 값 | 설명 |
|---|---|---|
| `description` | 문자열 | 목록과 `omp ttsr list`에 나오는 설명 |
| `condition` | 정규식 목록 | 출력에서 찾을 글자 패턴 |
| `astCondition` | AST 패턴 목록 | `edit`와 `write`가 쓰는 코드에서 찾을 구조 |
| `question` | 예/아니요 질문 | 판정 모델이 끝난 출력을 보고 답한다 |
| `scope` | `text`, `thinking`, `tool`, `tool:<이름>(<경로 글롭>)` | 감시할 대상 |
| `globs` | 경로 글롭 목록 | 파일 경로 조건 |
| `agents` | 에이전트 이름 글롭 | 적용할 에이전트. `main`은 최상위 세션 |
| `interruptMode` | `always`, `prose-only`, `tool-only`, `never` | 끼어들 대상 |
| `repeatMode` | `once`, `after-gap`, `always` | 다시 끼어드는 조건 |
| `alwaysApply` | 참/거짓 | 시스템 프롬프트에 본문을 싣는다 |
| `enabled` | `false` | 규칙을 불러오지 않는다 |

목록 필드 안의 항목은 하나만 일치해도 걸립니다. `question`은 `ttsr.judge`가 기본값 `auto`일 때 전용 판정 모델이 있어야 동작하고, 출력을 끊지 못하며, `ttsr test`와 `ttsr scan`에서도 평가되지 않습니다. 이 문서의 예제는 결과가 항상 같은 `condition`과 `astCondition`만 씁니다.

`condition`에 `*.ts`처럼 파일 글롭으로 보이는 값을 쓰면 정규식이 아니라 "이 파일을 고칠 때"라는 뜻으로 바뀝니다. 규칙이 예상보다 자주 걸린다면 `omp ttsr list`에서 `scope`가 바뀌었는지 보세요.

---

## 어디를 볼지 정하기: `scope`, `globs`, `agents`

### 감시 대상은 글, 추론, 도구 인자 셋입니다

| `scope` | 보는 곳 |
|---|---|
| 생략 | 답변 글과 모든 도구 인자. **추론은 보지 않는다** |
| `text` | 답변 글 |
| `thinking` | 추론 과정 |
| `tool:bash` | `bash`의 인자 |
| `tool:edit(*.ts)` | `.ts` 파일을 고치는 `edit`가 추가하는 내용 |

OMP-21에는 추론만 보는 규칙이 있습니다. "이번엔 테스트를 건너뛰자"는 계획을 행동으로 옮기기 전에 잡는 용도입니다.

```markdown
---
description: Catch test-skipping shortcuts inside model thinking/reasoning stream
condition:
  - 'SKIP_TESTS_SHORTCUT'
scope:
  - thinking
---
추론(thinking) 단계에서 테스트 실행을 생략(`SKIP_TESTS_SHORTCUT`)하려는 계획을 세우지 마세요.
변경 후에는 반드시 관련 단위 테스트와 검증 명령을 실행하세요.
```

같은 글자를 답변에 쓰면 걸리지 않습니다. 추론을 공개하지 않는 모델에서는 이 규칙이 볼 내용이 없다는 점도 기억하세요.

### 셋을 함께 쓰면 모두 만족해야 걸립니다

```markdown
---
description: Guard destructive SQL DDL in write calls on migrations for reviewer/scout agents
condition:
  - 'DROP\s+TABLE|TRUNCATE\s+TABLE'
scope:
  - tool:write
globs:
  - 'db/migrations/**/*.sql'
agents:
  - reviewer
  - scout
---
```

| 도구 | 경로 | 에이전트 | 결과 |
|---|---|---|---|
| `write` | `db/migrations/002_drop.sql` | `reviewer` | 걸림 |
| `write` | `db/migrations/002_drop.sql` | `scout` | 걸림 |
| `edit` | `db/migrations/002_drop.sql` | `reviewer` | 통과(`scope`가 다름) |
| `write` | `src/query.sql` | `reviewer` | 통과(`globs`가 다름) |
| `write` | `db/migrations/002_drop.sql` | `main` | 통과(`agents`가 다름) |

이 표는 OMP-21이 직접 검증한 결과입니다. 셋째 줄은 규칙의 빈틈이기도 합니다. `write`만 적으면 `edit`로 고칠 때는 통과합니다. 파일 내용을 지키려는 규칙이라면 `tool:edit(…)`와 `tool:write(…)`를 함께 적으세요.

`agents`가 맞지 않는 규칙은 그 세션에 아예 등록되지 않습니다. 시험할 때는 `--agent`로 이름을 정합니다([OMP-04](../../../examples/omp/04-ttsr-agent-and-scan/)).

```bash
omp ttsr test --agent scout --source tool --tool bash "kubectl apply -f prod.yaml"   # 걸림
omp ttsr test --agent main  --source tool --tool bash "kubectl apply -f prod.yaml"   # 통과
```

---

## 정규식과 AST 중 무엇을 쓸까

정규식은 글자를 보기 때문에 주석과 문자열에도 걸립니다. `astCondition`은 Tree-sitter로 만든 구문 트리에서 구조를 찾으므로 실제 코드만 잡습니다.

| | `condition`(정규식) | `astCondition`(AST) |
|---|---|---|
| 볼 수 있는 곳 | 글, 추론, 모든 도구 인자 | 코드를 쓰는 도구(`edit`, `write`)의 내용 |
| 판정 시점 | 출력되는 도중 | 도구 인자가 완성된 뒤, 실행 직전 |
| 주석과 문자열 | 걸린다 | 걸리지 않는다 |
| 언어 판단 | 하지 않는다 | 파일 확장자로 정한다 |
| 어울리는 규칙 | 셸 명령, 금지 문구 | 금지 API, 금지 문법 |

두 가지를 덧붙입니다.

- AST는 **이번 호출이 추가하는 내용만** 봅니다. 파일에 이미 있던 코드는 검사하지 않습니다. 기존 코드는 뒤에 나오는 `ttsr scan`으로 봅니다.
- 정규식은 되돌아가기(backtracking)로 멈추는 일이 없는 엔진으로 실행됩니다. 성능 때문에 패턴을 억지로 단순하게 만들 필요는 없습니다.

### 세 언어를 다루는 규칙 다섯 개

[OMP-20](../../../examples/omp/20-ttsr-multilang-ast-catalog/)은 바로 가져다 쓸 수 있는 AST 규칙 다섯 개를 담고 있습니다.

| 규칙 | 언어 | 패턴 | 걸리지 않는 예 |
|---|---|---|---|
| `no-ts-any` | TypeScript | `$X as any`, `const $X: any = $Y` 등 12개 | `unknown`, 주석, 문자열 |
| `no-console-log` | TypeScript | `console.log($$$ARGS)` | 주석, 문자열 |
| `no-py-bare-except` | Python | `except:` 블록 | `except ValueError:` |
| `no-py-eval` | Python | `eval($$$ARGS)` | `model.eval()` |
| `no-go-panic` | Go | `panic($$$ARGS)` | 주석, 문자열 |

여러 줄로 된 패턴도 쓸 수 있습니다.

```markdown
---
description: Disallow bare except clauses in Python via Tree-sitter AST
astCondition:
  - |
    except:
      $$$BODY
scope:
  - 'tool:edit(*.py)'
  - 'tool:write(*.py)'
---
```

같은 폴더를 정규식 규칙(`compare-regex/naive-console-regex.md`)과 AST 규칙으로 각각 검사하면 차이가 드러납니다. 정규식은 주석과 문자열에만 `console.log`가 있는 `clean.ts`까지 두 파일을 지적하고, AST는 실제로 어긴 `violating.ts` 하나만 지적합니다.

구조로 찾는 대신 모양을 하나씩 적어 주어야 합니다. `no-ts-any`의 패턴이 12개인 이유입니다. `let` 선언, 화살표 함수, 반환 타입이 모두 다른 구조이므로, 빠뜨린 모양은 통과합니다. 새 규칙을 만들면 잡고 싶은 코드를 모양별로 `ttsr test`에 넣어 보세요.

시험할 때는 `--path`가 필요합니다. 확장자가 없으면 언어를 알 수 없어 AST 규칙이 조용히 넘어갑니다.

```bash
omp ttsr test --source tool --tool edit "console.log('x')"                    # 통과로 나온다
omp ttsr test --source tool --tool edit --path src/a.ts "console.log('x')"    # no-console-log
```

---

## 내장 규칙 26개

OMP에는 Go 8개, Rust 5개, TypeScript 13개의 규칙이 들어 있고 기본으로 켜져 있습니다. 21개는 정규식, 5개는 AST입니다.

| 언어 | 예 |
|---|---|
| Go | `go-ioutil`(폐기된 `io/ioutil`), `go-join-hostport`, `go-range-int`(AST) |
| Rust | `rs-box-leak`, `rs-lazylock` |
| TypeScript | `ts-no-any`, `ts-import-type`, `ts-no-test-timers`, `ts-redundant-clear-guard`(AST) |

내장 규칙은 **출력을 끊지 않습니다.** 도구가 실행된 뒤 참고용 알림만 덧붙이고, 실제로 어긴 경우에만 고치라고 안내합니다. 멈추고 다시 쓰게 하는 것은 팀 규칙의 기본 동작입니다.

`ts-no-tiny-functions`나 `ts-no-return-type`처럼 취향이 드러나는 규칙도 있으니 팀 방침과 맞는지 살펴보세요. 맞지 않으면 골라서 끕니다.

```yaml
ttsr:
  disabledRules:        # 이름으로 끄기. 팀 규칙에도 통한다
    - ts-no-tiny-functions
  # builtinRules: false # 내장 규칙을 모두 끄기
```

---

## 동작 바꾸기: 전역 설정과 규칙별 설정

| 키 | 기본값 | 규칙에서 바꾸기 | 뜻 |
|---|---|---|---|
| `ttsr.enabled` | `true` | | 전체 스위치 |
| `ttsr.interruptMode` | `always` | 가능 | 무엇이 걸렸을 때 끼어들지 |
| `ttsr.repeatMode` | `once` | 가능(`always`는 규칙 전용) | 같은 규칙이 다시 끼어드는 조건 |
| `ttsr.repeatGap` | `10` | | `after-gap`일 때 기다릴 턴 수 |
| `ttsr.contextMode` | `discard` | | 끊긴 출력을 버릴지 남길지 |
| `ttsr.builtinRules` | `true` | | 내장 규칙 사용 |
| `ttsr.disabledRules` | `[]` | | 끌 규칙 이름 |
| `ttsr.judge` | `auto` | | `question` 규칙의 판정 |

`interruptMode`와 `repeatMode`는 양쪽에 모두 쓸 수 있고 규칙에 적은 값이 이깁니다. 전역은 부드럽게 두고 중요한 규칙만 강하게 만드는 구성이 가능합니다.

### `interruptMode`: 끊을지, 끝난 뒤 알릴지

| 값 | 글이나 추론이 걸리면 | 도구 인자가 걸리면 |
|---|---|---|
| `always` | 끊고 다시 | 실행 전에 막는다 |
| `tool-only` | 끝난 뒤 알림 | 실행 전에 막는다 |
| `prose-only` | 끊고 다시 | **실행된 뒤** 알림 |
| `never` | 끝난 뒤 알림 | **실행된 뒤** 알림 |

OMP-21은 `bash` 규칙 하나를 세 가지 값으로 실행해 비교합니다. `tool-only`에서는 명령이 실행되지 않았고, `prose-only`와 `never`에서는 실행된 다음 알림이 왔습니다. 위험한 명령을 다루는 규칙에 뒤의 두 값을 쓰면 안 되는 이유입니다.

### `repeatMode`: 몇 번이나 끼어들지

- `once`(기본): 세션에서 한 번만 끼어듭니다. 두 번째 위반은 그대로 통과합니다.
- `after-gap`: 끼어든 뒤 `repeatGap`만큼 턴이 지나면 다시 끼어듭니다.
- `always`: 턴이 바뀔 때마다 다시 끼어들 수 있습니다. 규칙 파일에서만 쓸 수 있습니다.

OMP-21에서 같은 위반을 두 번 하게 하면 `once`는 요청이 두 번에서 끝나고, `repeatGap: 0`인 `after-gap`은 세 번까지 나갑니다. 기록은 세션에 저장되므로 `once` 규칙은 `--continue`로 이어 열어도 다시 끼어들지 않습니다.

되풀이해서는 안 되는 위반에는 규칙마다 값을 적어 두세요.

```yaml
interruptMode: tool-only
repeatMode: always
```

`always`도 빈틈없는 차단은 아닙니다. 안내를 받고 다시 쓰는 바로 그 턴에는 같은 규칙이 또 끼어들지 않습니다. 무한 반복을 막기 위한 동작입니다.

### `contextMode`: 끊긴 출력의 처리

`discard`는 어긴 출력을 대화에서 지우고, `keep`은 남겨 둔 채 안내를 덧붙입니다. 잘못된 예가 컨텍스트에 남으면 다시 따라 할 수 있으니 보통은 기본값이 낫습니다. 긴 답변의 끝부분에서 걸리는 규칙이라 앞부분을 살리고 싶을 때만 `keep`을 고려하세요.

---

## 명령줄에서 시험하고, 저장소 전체를 검사하기

| 명령 | 하는 일 |
|---|---|
| `omp ttsr list` | 등록된 규칙과 출처(`native`, `builtin-defaults`)를 보여 준다 |
| `omp ttsr test "<내용>"` | 한 조각이 어떤 규칙에 걸리는지 본다 |
| `omp ttsr scan <폴더>` | 폴더의 파일을 규칙으로 검사한다 |

| 플래그 | 뜻 |
|---|---|
| `--source`, `--tool`, `--path`, `--agent` | 어떤 상황의 출력인지 정한다 |
| `--file <경로>` | 내용을 파일에서 읽는다. `-`는 표준 입력 |
| `-r <규칙.md>` | 이 규칙 하나만 평가한다. 프로젝트 규칙은 읽지 않는다 |
| `-v` | 걸리지 않은 규칙(`test`)이나 걸린 파일(`scan`)까지 보여 준다 |
| `--json` | 스크립트용 출력 |

### CI에서 쓰려면 결과를 직접 판정해야 합니다

`omp ttsr scan`은 위반을 찾아도 **종료 코드가 0**입니다. 명령만 CI에 넣으면 항상 성공합니다. JSON의 `summary.totalMatches`를 보고 실패시켜야 합니다.

내장 규칙도 함께 평가된다는 점도 고려해야 합니다. OMP-20의 `sample-src`를 그냥 검사하면 내장 `ts-no-any`(정규식)가 `violating.ts`는 물론 규칙을 어기지 않은 `clean.ts`까지 지적해 7건이 나옵니다. 팀 규칙만 쓰면 5건입니다. `ttsr` 명령은 `--config`를 받지 않으므로 환경 변수 `PI_CONFIG_FILES`로 설정을 얹습니다.

```yaml
# ttsr-ci.yml
ttsr:
  builtinRules: false
```

```bash
set -euo pipefail
PI_CONFIG_FILES=ttsr-ci.yml omp ttsr scan sample-src --json > ttsr.json
jq -r '.files[] | "\(.filePath): \([.matches[].name] | join(", "))"' ttsr.json
# 위반이 있거나 검사한 파일이 없으면 종료 코드 1
jq -e '.summary.scannedFiles > 0 and .summary.totalMatches == 0' ttsr.json
```

이 문서를 쓰면서 격리된 환경에서 실행한 결과입니다. 마지막 줄의 `false`와 함께 종료 코드 1로 끝나고, 위반이 없는 폴더에서는 0으로 끝납니다.

```text
sample-src/go/violating.go: no-go-panic
sample-src/py/violating.py: no-py-bare-except, no-py-eval
sample-src/ts/violating.ts: no-console-log, no-ts-any
false
```

- 결과는 파일과 규칙 단위입니다. 줄 번호는 나오지 않으므로, 위치까지 필요하면 `ast_grep`이나 `grep`을 이어서 씁니다.
- 폴더만 받습니다. 파일 경로를 주면 `No files found to scan`이 나오고 이때도 종료 코드는 0입니다. 위 스크립트가 `scannedFiles`를 함께 보는 이유입니다. 바뀐 파일만 검사하려면 임시 폴더에 복사한 뒤 넘기세요.
- `-r`는 한 번에 하나만 적용됩니다. 여러 규칙을 쓰려면 `.omp/rules/`에 두고 실행합니다.
- `.gitignore`에 있는 파일과 5MB가 넘는 파일은 건너뜁니다. `--no-gitignore`와 `--max-bytes`로 바꿀 수 있습니다.

PR 전체를 검사하는 흐름은 [OMP-34](../../../examples/omp/34-combined-ci-pr-audit-platform/)와 [5장](05-security-and-troubleshooting.md)에서 이어집니다.

---

## TTSR, 확장, 인터셉터 중 무엇을 쓸까

| 하고 싶은 일 | 알맞은 도구 | 이유 |
|---|---|---|
| 코드 작성 습관 고치기 | TTSR(`astCondition`) | 어긴 순간에 이유와 대안을 알려 줄 수 있다 |
| 답변이나 추론의 문구 막기 | TTSR(`condition`) | 코드 없이 규칙 파일만으로 글과 추론을 지켜볼 수 있다 |
| `cat` 대신 `read`를 쓰게 하기 | `bashInterceptor` | 설정만으로 매번 막고 대체 도구를 알려 준다 |
| 특정 명령을 절대 실행하지 못하게 하기 | `bash.patterns`의 `deny`, `tools.approval` | 횟수 제한 없이 실행 단계에서 판정한다 |
| 파일이나 외부 상태를 보고 판단하기 | 확장([4장](04-extensions-plugins-and-agents.md)) | 코드로 조건을 계산할 수 있다 |
| 도구 결과에서 비밀 값 가리기 | 확장 | TTSR은 모델의 출력만 보고 도구 결과는 보지 않는다 |

판단 기준은 "한 번이라도 통과하면 사고인가"입니다. 그렇다면 승인 정책이나 확장으로 막고, TTSR은 모델이 왜 막혔는지 이해하게 돕는 역할로 함께 씁니다. 예를 들어 `rm -rf`는 `bash.patterns`로 거부하고, TTSR 규칙에는 안전한 정리 절차를 적어 두는 식입니다. 다만 `bash.patterns`와 `scope: tool:bash`는 `bash` 도구만 봅니다. `eval`에서 실행하는 셸은 걸리지 않으므로 `tools.approval.eval`도 함께 정해야 합니다([0장](00-architecture-and-tools.md)).

---

## 자주 겪는 문제

| 증상 | 확인할 것 |
|---|---|
| `omp ttsr list`에 규칙이 없다 | 작업 폴더의 `.omp/rules/`에 있는지, `condition`이나 `astCondition`이 있는지, `disabledRules`에 없는지 |
| 같은 이름의 규칙을 고쳤는데 그대로다 | 이름이 같으면 우선순위가 높은 쪽 하나만 남는다. `omp ttsr list`에서 출처를 본다 |
| 시험에서는 걸리는데 세션에서는 통과한다 | 이미 한 번 끼어들었는지(`once`), `agents`가 맞는지, `interruptMode`가 `never`인지 |
| AST 규칙이 시험에서 걸리지 않는다 | `--path`로 확장자를 주었는지, 코드 모양이 패턴과 같은지 |
| 추론을 보는 규칙이 반응하지 않는다 | `scope: thinking`을 적었는지, 모델이 추론을 내보내는지 |
| 여러 규칙이 연달아 걸려 느리다 | 자주 걸리는 규칙은 `AGENTS.md`에도 적어 미리 알린다 |

---

## 직접 해 보기

```bash
cd examples/omp/03-ttsr-regex-guard
omp ttsr list | head -n 12
omp ttsr test --source tool --tool edit --path src/app.ts "const x: any = 1;"   # 걸림
omp ttsr test --source tool --tool edit --path src/app.py "x: any = 1"          # 통과

cd ../20-ttsr-multilang-ast-catalog && python3 check.py        # AST 규칙 5개와 스캔
cd ../21-ttsr-sources-globs-and-live-stream && python3 check.py  # 실제로 끊고 다시 쓰는 과정
```

그다음 최근 코드 리뷰에서 두 번 이상 나온 지적을 하나 골라 규칙으로 만들어 보세요. 걸려야 할 코드와 걸리면 안 될 코드를 세 개씩 준비해 `ttsr test`로 확인하고, `scan`으로 기존 코드에 얼마나 걸리는지 본 뒤 커밋하면 됩니다.

---

## 다음 단계

- [3장: Skills와 MCP](03-skills-and-mcp.md) — 규칙이 아니라 지식과 도구를 전달하는 방법
- [4장: 확장, 플러그인, 에이전트](04-extensions-plugins-and-agents.md) — 코드로 판단해야 하는 정책
- [5장: 보안과 문제 해결](05-security-and-troubleshooting.md) — 승인 정책, 인터셉터, CI 구성
