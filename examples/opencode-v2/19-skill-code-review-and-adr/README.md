# V2-19: 실전 도메인 스킬 팩 — 팀 코드 리뷰(`references/`)와 ADR 작성(`templates/`)

- **난이도**: ★★☆ · **모델**: 불필요(자동 검증은 `FakeLLM` 사용) · **기준**: opencode `v2.6.7`

## 무엇을 보여 주나

스킬은 `SKILL.md` 한 장으로 끝나지 않습니다. 실무에서는 **체크리스트 절차(`SKILL.md`)**와 **상세 기준표(`references/`)·빈 문서 양식(`templates/`)**을 분리해 묶어 두면, 평상시 프롬프트 토큰은 거의 쓰지 않으면서도 해당 업무가 시작되는 순간에만 필요한 기준서와 템플릿을 정확히 불러올 수 있습니다.

이 예제는 v1의 대표 도메인 스킬(S1b 팀 코드 리뷰 + S2c ADR 작성)을 v2 스킬 팩 구조로 통합하고, 실제 `opencode v2.6.7` 바이너리에서 다음을 검증합니다.

1. **점진적 공개(Progressive Disclosure)**: 1턴 요청에는 두 스킬의 `name`·`description`만 주입되고, 두 `SKILL.md` 본문과 동봉 참조/템플릿 내용은 전혀 올라가지 않음
2. **동봉 파일 자동 나열(`<skill_files>`)**: `skill({id: "code-review"})` 또는 `skill({id: "adr-writer"})`를 호출하면 v2 런타임이 스킬 본문과 함께 `<skill_files>` 블록에 동봉 파일(`references/severity-rubric.md`, `templates/adr-template.md`)의 절대 경로를 자동 첨부
3. **읽기 전용 코드 리뷰**: 의도된 6개 결함이 심어진 `sample/orders.py`와 동봉 심각도 기준표를 읽어 고정 표 형식(`심각도 | 위치 | 문제 | 제안` + `## 요약`)으로 보고하고 원본 코드는 건드리지 않음
4. **번호 자동 증가 ADR 작성**: 기존 `docs/adr/0001-*.md`와 동봉 템플릿을 읽고 다음 번호 `0002`로 필수 섹션을 모두 채운 새 ADR을 생성하며 기존 `0001`은 보존

## v1 대비 변화와 핵심 개념

| 항목 | v1 스킬 | v2 스킬 (`v2.6.7`) |
| --- | --- | --- |
| 스킬 도구 인자 | `skill({name: "..."})` | **`skill({id: "..."})`** |
| 동봉 파일 전달 | `<skill_content>` 내 상대 경로 안내 | `<skill_content name="...">` + **`Base directory` + `<skill_files><file>...</file></skill_files>`** 자동 제공 |
| 핫리로드 | 재시작 필요 | `.opencode/skills/` 저장 즉시 파일 감시로 반영 |
| 멀티 하네스 호환 | `.opencode/skills/` 중심 | `.opencode/skills/` 및 `.agents/skills/` 동시 지원 |

### `sample/orders.py`에 심어 둔 결함 정답지 (총 6건)

| # | 위치 | 영역 | 등급 | 결함 |
| --- | --- | --- | --- | --- |
| 1 | `PAYMENT_API_KEY` (5행) | 보안 | 치명 | 결제 API 키 소스 하드코딩(예제용 가짜 키) |
| 2 | `get_orders` (12행) | 보안 | 치명 | `customer` f-string SQL 조합 → SQL 인젝션(`x' OR '1'='1`로 전체 고객 주문 노출) |
| 3 | `export_receipt` (20행) | 보안 | 치명 | `filename` 경로 검증 누락 → `../escaped.txt` 경로 탐색으로 임의 파일 쓰기 |
| 4 | `proc` (27행) | 로깅 | 치명 | 카드 번호를 `print`로 평문 출력 |
| 5 | `proc` (30~32행) | 정합성 | 치명 | `charge()` 호출 전에 `paid = 1`을 먼저 커밋해 결제 실패 시 데이터 오염 |
| 6 | `proc` (33~34행) / `c`, `proc` | 에러·이름 | 주의/제안 | 맨 `except: pass` 예외 삼킴, 의미 불명확한 이름(`c`, `proc`), 단위 테스트 부재 |

`check.py` 1번 검증은 이 중 2번(SQL 인젝션)과 3번(경로 탐색)이 실제로 악용 가능함을 임시 폴더에서 직접 재현합니다.

## 파일 구성

```text
19-skill-code-review-and-adr/
├── README.md                                                 이 문서
├── check.py                                                  결함 재현·점진적 공개·양쪽 스킬 로드·산출물·음성 케이스 9항목 검증
├── sample/orders.py                                          의도된 결함 6건이 심어진 주문·결제 모듈
├── docs/adr/
│   └── 0001-use-sqlite-for-local-orders.md                   기존 ADR 예시 (다음 번호 0002의 기준)
└── .opencode/skills/
    ├── code-review/
    │   ├── SKILL.md                                          5대 검토 영역 + 출력 형식 + 읽기 전용 규칙
    │   └── references/severity-rubric.md                     심각도 등급(치명/주의/제안)·머지 게이트·Python 수정 패턴
    └── adr-writer/
        ├── SKILL.md                                          번호 부여·템플릿 준수·사실 지어내지 않기·Superseded 규칙
        └── templates/adr-template.md                         표준 ADR 빈 양식 (맥락/결정/대안/결과)
```

## 실행 방법

### 1. 자동 검증 실행 (권장, 모델 불필요)

```bash
cd examples/opencode-v2/19-skill-code-review-and-adr
python3 check.py
```

ADR 파일 생성 테스트는 샌드박스 임시 폴더(`sb.root / "adr-work"`)에서 실행되므로 실행 후에도 저장소의 `docs/adr/`에는 `0001` 파일만 깔끔하게 남습니다.

### 2. 실제 모델로 두 스킬 차례로 체험하기

```bash
cd examples/opencode-v2/19-skill-code-review-and-adr

# 1) 코드 리뷰 스킬 호출 (읽기 전용)
opencode --standalone run --auto "sample/orders.py 코드 리뷰해줘"

# 2) 리뷰 결과를 바탕으로 아키텍처 결정 기록(ADR 0002) 작성
# (저장소 오염을 피하려면 임시 폴더에 복사해 실행하거나 작성 후 git clean하세요)
opencode --standalone run --auto "주문 결제 모듈에 SQL 파라미터 바인딩과 환경 변수 시크릿 주입을 의무화하기로 했어. ADR로 남겨줘"
```

## 기대 결과

`python3 check.py` 실행 시 9개 검증이 모두 통과합니다.

```text
[PASS] 1) sample/orders.py의 의도된 결함 2종(SQL 인젝션·경로 탐색) 실제 재현 확인
[PASS] 2) 점진적 공개: 1턴 요청에 두 스킬 메타데이터만 노출되고 본문/참조/템플릿 마커는 미포함
[PASS] 3) skill({id: 'code-review'}) 호출 시 본문 마커와 <skill_files> 내 severity-rubric.md 경로 반환
[PASS] 4) 동봉 rubric([RUBRIC-V2-SEVERITY])·orders.py 열람 후 심각도 표/요약 출력 및 원본 파일 무변경
[PASS] 5) skill({id: 'adr-writer'}) 호출 시 본문 마커와 <skill_files> 내 adr-template.md 경로 반환
[PASS] 6) 동봉 템플릿([ADR-TEMPLATE-V2])과 기존 0001 ADR 파일을 정상 열람
[PASS] 7) 신규 ADR 0002 파일이 템플릿 필수 섹션을 모두 갖추어 생성되고 기존 0001은 무변경 보존됨
[PASS] 8) 존재하지 않는 스킬 ID 호출 시 세션 크래시 없이 오류 상태로 처리됨
[PASS] 9) 검증 완료 후 예제 원본 저장소(docs/adr/, sample/orders.py)에 잔여 파일이나 변경 없음
== 9 checks, 0 failed, 0 warnings
```

## 실전 함정 및 주의사항

1. **v1의 `skill({name: ...})` 습관 주의**: opencode v2의 `skill` 도구 파라미터 이름은 `id`입니다(`skill({id: "code-review"})`). 자동화 스크립트나 프롬프트 예시를 v1에서 옮길 때 `name`이 남아 있으면 스키마 검증에 걸립니다.
2. **스킬 본문에 기준표·템플릿 전체를 욱여넣지 마세요**: `SKILL.md`가 길어지면 스킬을 켤 때마다 컨텍스트를 과도하게 차지합니다. 절차는 `SKILL.md`에, 긴 루브릭과 양식은 `references/`·`templates/`로 분리해 필요할 때 `read`하게 설계하세요.
3. **동봉 파일 목록(`<skill_files>`) 샘플링 주의**: v2 런타임은 스킬 로드 응답에 `Note: file list is sampled.` 안내와 함께 동봉 파일을 나열합니다. 파일 수가 많은 스킬에서는 `SKILL.md` 본문에 핵심 상대 경로(`references/severity-rubric.md`, `templates/adr-template.md`)를 명시적으로 적어 두어야 모델이 빠뜨리지 않습니다.
4. **description에 실제 사용자 발화 키워드 넣기**: 점진적 공개 단계에서는 오직 `name`과 `description`만 모델에 보입니다. "리뷰해줘", "PR 리뷰", "ADR로 남겨줘" 같은 실제 트리거 표현을 `description`에 담아 두어야 자동 선택률이 높아집니다.
