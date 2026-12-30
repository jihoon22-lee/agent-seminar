# OMP-20: 다국어 Tree-sitter `astCondition` TTSR 카탈로그 (TypeScript · Python · Go)

- **난이도**: ★★★ · **모델**: 불필요(자동 검증은 `omp ttsr` + `FakeLLM`) · **기준**: omp/19.8.11

## 무엇을 보여 주나

정규식(`condition`)만으로 코드 금지 규칙을 작성하면 주석(`// console.log(...)`, `# eval(x)`), 문서 문자열, 메서드 이름(`model.eval()`) 등에서 반복적으로 **오탐(false positive)** 이 발생합니다.
OMP `19.8.11`의 **`astCondition`** 은 내장 Tree-sitter 파서로 실제 구문 트리 노드를 매칭하므로, 주석·문자열·무관한 메서드를 무시하고 실제 위반 구문만 정밀하게 차단합니다.

이 예제는 실무에서 바로 채택할 수 있는 **3개 언어(TypeScript / Python / Go) 5종 AST TTSR 카탈로그**를 구성하고, 정규식 대조군과 실시간 스트림 차단까지 한 번에 검증합니다.

### 카탈로그 구성 (`.omp/rules/`)

| 규칙 파일 | 언어 | `astCondition` 핵심 패턴 | 잡는 것 | 무시하는 것 |
| --- | --- | --- | --- | --- |
| `no-ts-any.md` | TypeScript | `const/let/var $X: any = $Y`, `$X as any`, `type $T = any`, `function $F($P: any)...`, `($P: any) => $BODY` | 변수·인자·반환·단언·타입 별칭의 `any` | 주석, 문자열 리터럴, `unknown` |
| `no-console-log.md` | TypeScript | `console.log($$$ARGS)` | 실제 `console.log(...)` 호출 | `// console.log(...)`, `"console.log(x)"` |
| `no-py-bare-except.md` | Python | `except:\n  $$$BODY` | 예외 타입을 생략한 bare `except:` | `except ValueError:`, `# except:`, `"except:"` |
| `no-py-eval.md` | Python | `eval($$$ARGS)` | 내장 `eval(...)` 호출 | `model.eval()` 메서드 호출, 주석, 문자열 |
| `no-go-panic.md` | Go | `panic($$$ARGS)` | 실제 `panic(...)` 호출 | `// panic(...)`, `` `panic(...)` `` |

## 파일 구성

```text
20-ttsr-multilang-ast-catalog/
├── README.md                              이 문서
├── check.py                               다국어 정탐/오탐 0건·스캔·정규식 대조·실시간 차단 10항목 검증
├── .omp/rules/
│   ├── no-ts-any.md                       TS `any` 애너테이션/단언 금지 (AST)
│   ├── no-console-log.md                  TS `console.log(...)` 금지 (AST)
│   ├── no-py-bare-except.md               Python bare `except:` 금지 (AST)
│   ├── no-py-eval.md                      Python `eval(...)` 금지 (AST)
│   └── no-go-panic.md                     Go `panic(...)` 금지 (AST)
├── compare-regex/
│   └── naive-console-regex.md             정규식 오탐 대조군 (`-r` 격리 테스트 전용)
└── sample-src/
    ├── ts/{clean.ts, violating.ts}        주석·문자열 함정이 포함된 TS 정상/위반 샘플
    ├── py/{clean.py, violating.py}        `model.eval()`·typed `except` 포함 Python 정상/위반 샘플
    └── go/{clean.go, violating.go}        주석·raw string 함정이 포함된 Go 정상/위반 샘플
```

## 따라 하기

```bash
cd examples/omp/20-ttsr-multilang-ast-catalog

# 1. 등록된 5개 AST 룰 확인
omp ttsr list --json

# 2. 언어별 단일 스니펫 테스트 (확장자로 Tree-sitter 언어를 추론하므로 --path 필수!)
omp ttsr test --source tool --tool edit --path src/app.ts "const x: any = 1;"
omp ttsr test --source tool --tool edit --path src/app.ts '// const x: any = 1;'
omp ttsr test --source tool --tool edit --path app/worker.py $'try:\n    run()\nexcept:\n    pass'
omp ttsr test --source tool --tool edit --path app/worker.py "model.eval()"
omp ttsr test --source tool --tool edit --path pkg/svc.go 'package svc; func F() { panic("boom") }'

# 3. 전체 디렉터리 정적 스캔 (위반이 있어도 exit 0이므로 CI에서는 JSON을 읽어 실패 처리)
omp ttsr scan --json sample-src/
omp ttsr scan --json sample-src/ | jq -e '.summary.totalMatches == 0'   # 위반이 있으면 exit 1

# 4. 정규식 vs AST 오탐 대조 (동일한 sample-src/ts 디렉터리 대상 — omp ttsr scan은 디렉터리 경로 입력)
omp ttsr scan --json -r compare-regex/naive-console-regex.md sample-src/ts
omp ttsr scan --json -r .omp/rules/no-console-log.md sample-src/ts

# 5. 자동 검증 실행
python3 check.py
```

## 핵심 포인트 & 주의 사항

1. **`--path` 확장자 추론 필수**: `astCondition`은 `--path`의 파일 확장자(`.ts`, `.tsx`, `.py`, `.go`)로 Tree-sitter 문법을 선택합니다. `--path` 없이 스니펫만 넘기면 AST 파서가 언어를 결정할 수 없어 매칭되지 않습니다.
2. **메서드 호출과 함수 호출의 구별**: Python에서 `eval($$$ARGS)`는 자유 함수 `eval(expr)`만 잡고 PyTorch 스타일의 `model.eval()`은 다른 AST 노드(`attribute`)이므로 오탐이 없습니다.
3. **내장 기본 룰과의 상호작용**: OMP는 기본적으로 `ts-no-any` 등 26종의 `builtin-defaults` TTSR 룰을 함께 로드합니다. CI 스캔에서 팀 커스텀 AST 카탈로그만 독립 평가하려면 `config.yml`에 `ttsr.builtinRules: false`를 지정하거나 `ttsr.disabledRules`로 중복 내장 룰을 비활성화하세요.
4. **실행 직전 차단**: `astCondition`은 글자가 흘러나오는 도중이 아니라 도구 인자가 **완성된 뒤, 실행 직전**에 평가됩니다(스트리밍 도중 끊는 것은 정규식 `condition`). `ttsr.interruptMode: always`(기본값)에서는 `eval(...)`이 들어간 `write` 호출이 실행 전에 취소되고 `<system-interrupt reason="rule_violation" rule="no-py-eval">`이 주입되므로 위험한 파일이 디스크에 쓰이지 않습니다.
