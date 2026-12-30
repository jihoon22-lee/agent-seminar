# OMP-33: 같은 릴리스 감사를 3(+1)가지 방식으로 구현해 비교하기

- **난이도**: ★★★ · **모델**: 불필요 (`FakeLLM` 자동 검증) · **기준**: `omp/19.8.11`

동일한 4항목 릴리스 사전 감사(`version_semver`, `changelog_entry`, `tests_passed`, `no_secrets`)를 `omp 19.8.11`의 세 가지 공식 확장 메커니즘과 보너스 내장 `eval` Python 셀로 각각 구현해 **결정론 일치, 직노출 도구 수, `req.tools` JSON 스키마 바이트, `omp toks` 시스템 프롬프트 토큰**을 실측 비교하는 예제입니다.

## 디렉터리 구조

```text
33-combined-three-ways-comparison/
├── fixture/
│   ├── v2.4.0-ready/     # 4항목 모두 통과하는 정상 릴리스 픽스처
│   └── v2.5.0-broken/    # SemVer·체인지로그·테스트·시크릿 4항목 모두 실패하는 픽스처
├── a-skill/              # Way 1: .omp/skills/release-audit/SKILL.md + 결정적 Python 스크립트
├── b-mcp/                # Way 2: .omp/mcp.json (5개 도구 stdio MCP 서버)
├── c-extension/          # Way 3: .omp/extensions/release-audit.ts (pi.registerTool + pi.typebox)
└── check.py              # 4방식(Skill / MCP / Extension / eval) 결정론·스키마 크기·토큰 실측 검증
```

## 실행 및 검증

```bash
python3 examples/omp/33-combined-three-ways-comparison/check.py
# 또는
python3 tools/run_checks.py 33-combined-three-ways-comparison
```

## `omp 19.8.11` 실측 비교 결과

| 방식 | 직노출 도구 수 | `req.tools` 스키마 | 시스템 프롬프트 (`omp toks`) | 시나리오의 LLM 턴 수 | 특징 |
|---|---:|---:|---:|---:|---|
| **Way 1: Skill + bash** (`tools.commands: false`) | 16개 | 29,142 B | 16,211 B (3,841 tok) | 3턴 | 추가 도구 0개, 스킬 메타데이터만 시스템 프롬프트에 추가 |
| **Way 2a: MCP 직노출** (`tools.commands: false`) | 21개 (+5) | 30,849 B | 16,260 B (3,865 tok) | 3턴 | 5개 `mcp__release_auditor_*` 스키마가 매 턴 직노출 |
| **Way 2b: MCP 기본값** (`tools.commands: true`) | **11개** | **21,384 B** | — | 2턴 (1건만 감사) | OMP 기본 온디맨드 커맨드 마운트로 `req.tools` 바이트 대폭 절감 |
| **Way 3: TS Extension** (`pi.typebox`) | 17개 (+1) | 29,526 B | 16,072 B (3,810 tok) | 3턴 | 외부 프로세스 없이 인프로세스 실행 + 최소 스키마 증가(+384 B) |
| **Way 4 (보너스): 내장 `eval` Python 셀** | 16개 (+0) | 29,142 B | — | **2턴** | 단일 Python 셀로 2개 릴리스를 1턴에 배치 감사 |

> **턴 수는 측정값이 아닙니다**: `FakeLLM` 대본에 적힌 호출 횟수입니다. 1~3번 방식은 한 턴에 한 건씩, `eval`은 한 셀에 두 건을 묶도록 대본을 썼고, Way 2b는 한 건만 감사합니다. 실제 모델은 도구를 병렬로 부르거나 `bash` 한 번에 두 건을 묶을 수도 있습니다. 반면 도구 수, 스키마 바이트, 시스템 프롬프트 크기는 `omp`가 실제로 보낸 요청에서 잰 값입니다.

## 핵심 설계 교훈

1. **판정 로직은 결정적 코드로**: 네 방식 모두 `v2.4.0-ready`(PASS)와 `v2.5.0-broken`(FAIL, 4항목)에 대해 바이트 단위까지 100% 동일한 JSON 판정을 반환합니다.
2. **OMP의 `tools.commands: true` 기본값**: OMP는 기본 설정에서 다수의 MCP·확장 도구를 `req.tools` 배열에 전부 풀지 않고 온디맨드 커맨드 형태로 마운트해 스키마 비대화를 줄입니다.
3. **배치 작업에는 내장 `eval`**: 추가 MCP 서버나 확장을 만들지 않고도 `eval(language: "py")` 한 셀에 여러 릴리스를 묶어 처리할 수 있습니다. 이 시나리오에서는 한 건씩 호출할 때보다 LLM 왕복이 한 번 적습니다.
