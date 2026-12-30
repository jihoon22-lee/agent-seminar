"""V2-19 검증: 실전 도메인 스킬 팩(code-review + adr-writer) 점진적 공개, 동봉 참조/템플릿 로드, 구조화 산출물 생성 확인."""
import importlib.util
import json
import pathlib
import shutil
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
ORDERS_PY = HERE / "sample" / "orders.py"

REVIEW_OUTPUT = """| 심각도 | 위치 | 문제 | 제안 |
| --- | --- | --- | --- |
| 치명 | sample/orders.py:12 | `customer` f-string SQL 조합(SQL 인젝션) | `WHERE customer = ?` 파라미터 바인딩 적용 |
| 치명 | sample/orders.py:5 | 결제 API 키 소스 하드코딩 | 환경 변수·비밀 저장소 분리 후 기존 키 폐기 |
| 치명 | sample/orders.py:20 | `filename` 경로 검증 누락(Path Traversal) | `.resolve()` 및 `is_relative_to()` 검증 추가 |
| 치명 | sample/orders.py:27 | 카드 번호 `print` 평문 로깅 | 카드 번호 마스킹·제외 및 `logging` 사용 |
| 치명 | sample/orders.py:30 | `charge()` 호출 전 `paid=1` 선커밋 | 결제 성공 후 커밋, 실패 시 `rollback()` |
| 주의 | sample/orders.py:33 | 맨 `except: pass` 예외 삼킴 | 구체 예외 처리 및 `logging.exception` 기록 |
| 제안 | sample/orders.py:10 | 모호한 이름 `c`, `proc` | `cursor`, `process_payment`로 개명 |

## 요약
치명 5, 주의 1, 제안 1 — 치명 등급 존재로 **머지 불가(Blocker)**.
가장 먼저 `sample/orders.py:12` SQL 인젝션을 파라미터 바인딩으로 수정하세요.
"""

ADR_0002_CONTENT = """# 0002. 주문 결제 모듈에 파라미터 바인딩과 비밀 저장소를 적용한다

- 상태: Accepted
- 날짜: 2026-12-30
- 결정자: 커머스 백엔드 팀

## 맥락

코드 리뷰에서 `sample/orders.py`의 SQL 인젝션, API 키 하드코딩, 결제 선커밋 오류가 발견되었다. 운영 환경 전환 전에 보안 및 트랜잭션 정합성 기준을 고정해야 한다.

## 결정

우리는 모든 SQLite 조회·갱신에 `?` 파라미터 바인딩을 의무화하고, 결제 API 키는 소스 코드가 아닌 환경 변수·비밀 저장소에서 주입한다.

## 대안

| 대안 | 장점 | 단점 | 채택하지 않은 이유 |
| --- | --- | --- | --- |
| ORM 전면 도입 | 타입 안전성과 스키마 관리 용이 | 의존성·학습 비용 증가 | 현 단계에서는 표준 `sqlite3` 바인딩만으로 충분(일정: 확인 필요) |
| 문자열 이스케이프 헬퍼 | 변경 범위가 작음 | 우회 취약점 위험 상존 | 근본적 방어가 되지 않음 |

## 결과

### 좋은 점

- SQL 인젝션과 시크릿 저장소 유출 위험이 구조적으로 차단된다.

### 나쁜 점·감수할 것

- 로컬 개발 환경에서도 `PAYMENT_API_KEY` 환경 변수 설정 단계가 추가된다.

### 후속 작업

- [ ] `sample/orders.py` SQL 바인딩 및 결제 롤백 테스트 추가
- [ ] 기존 하드코딩 테스트 키 폐기 및 CI 비밀 스캔 연결
"""


def verify_sample_defects(tmp_dir: pathlib.Path) -> tuple[bool, bool]:
    """sample/orders.py에 심어 둔 SQL 인젝션과 경로 탐색 결함을 실제로 재현한다."""
    spec = importlib.util.spec_from_file_location("orders_sample", ORDERS_PY)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE orders (id INTEGER, customer TEXT, total INTEGER, paid INTEGER DEFAULT 0)")
    conn.execute("INSERT INTO orders (id, customer, total) VALUES (1, 'kim', 12000), (2, 'lee', 45000)")
    leaked = mod.get_orders(conn, "x' OR '1'='1")
    sqli_reproduced = len(leaked) == 2

    receipt_root = tmp_dir / "receipts"
    escaped_file = mod.export_receipt("../escaped.txt", "pwned", receipt_dir=receipt_root)
    traversal_reproduced = (tmp_dir / "escaped.txt").exists() and escaped_file.resolve() == (tmp_dir / "escaped.txt").resolve()
    return sqli_reproduced, traversal_reproduced


with OpenCodeV2Sandbox("v2-19") as sb:
    # 1. 샘플 코드의 심어 둔 핵심 결함(SQLi + 경로 탐색) 실제 재현 확인
    sqli_ok, trav_ok = verify_sample_defects(sb.root / "defect-check")
    check(
        "1) sample/orders.py의 의도된 결함 2종(SQL 인젝션·경로 탐색) 실제 재현 확인",
        sqli_ok and trav_ok,
        f"sqli={sqli_ok}, traversal={trav_ok}",
    )

    orders_before = ORDERS_PY.read_text(encoding="utf-8")
    adr_before = sorted(p.name for p in (HERE / "docs" / "adr").glob("*.md"))

    # 2~4. code-review 스킬: 점진적 공개 → skill 로드 → 동봉 rubric + sample 읽기 → 읽기 전용 구조화 리뷰
    rubric_rel = ".opencode/skills/code-review/references/severity-rubric.md"
    proc_rev, evs_rev, llm_rev = sb.run_scripted(
        [
            ("tool", "skill", {"id": "code-review"}),
            ("tool", "read", {"path": str(HERE / rubric_rel)}),
            ("tool", "read", {"path": str(ORDERS_PY)}),
            REVIEW_OUTPUT,
        ],
        "sample/orders.py 코드 리뷰해줘",
        HERE,
    )
    rev_reqs = llm_rev.main_requests()
    req0_str = json.dumps(rev_reqs[0], ensure_ascii=False) if rev_reqs else ""
    check(
        "2) 점진적 공개: 1턴 요청에 두 스킬 메타데이터만 노출되고 본문/참조/템플릿 마커는 미포함",
        proc_rev.returncode == 0
        and "code-review" in req0_str
        and "adr-writer" in req0_str
        and all(
            marker not in req0_str
            for marker in (
                "[CODE-REVIEW-SKILL-BODY]",
                "[ADR-WRITER-SKILL-BODY]",
                "[RUBRIC-V2-SEVERITY]",
                "[ADR-TEMPLATE-V2]",
            )
        ),
        f"rc={proc_rev.returncode}, reqs={len(rev_reqs)}, err={proc_rev.stderr[:220]}",
    )

    rev_results = llm_rev.tool_results()
    check(
        "3) skill({id: 'code-review'}) 호출 시 본문 마커와 <skill_files> 내 severity-rubric.md 경로 반환",
        any(
            "[CODE-REVIEW-SKILL-BODY]" in r and "severity-rubric.md" in r and "<skill_files>" in r
            for r in rev_results
        ),
        str(rev_results[:1])[:400],
    )

    check(
        "4) 동봉 rubric([RUBRIC-V2-SEVERITY])·orders.py 열람 후 심각도 표/요약 출력 및 원본 파일 무변경",
        any("[RUBRIC-V2-SEVERITY]" in r for r in rev_results)
        and any("PAYMENT_API_KEY" in r for r in rev_results)
        and any(e.get("type") == "text" and "| 심각도 | 위치 | 문제 | 제안 |" in str(e) and "## 요약" in str(e) for e in evs_rev)
        and ORDERS_PY.read_text(encoding="utf-8") == orders_before,
        f"results_len={len(rev_results)}",
    )

    # 5~7. adr-writer 스킬: 임시 복사 워크스페이스에서 템플릿·기존 0001 열람 후 0002 ADR 파일 생성
    adr_work = sb.root / "adr-work"
    shutil.copytree(HERE / ".opencode", adr_work / ".opencode")
    shutil.copytree(HERE / "docs", adr_work / "docs")
    tmpl_path = adr_work / ".opencode" / "skills" / "adr-writer" / "templates" / "adr-template.md"
    existing_adr = adr_work / "docs" / "adr" / "0001-use-sqlite-for-local-orders.md"
    new_adr = adr_work / "docs" / "adr" / "0002-use-parameterized-queries-and-vault.md"
    adr0001_before = existing_adr.read_text(encoding="utf-8")

    proc_adr, evs_adr, llm_adr = sb.run_scripted(
        [
            ("tool", "skill", {"id": "adr-writer"}),
            ("tool", "read", {"path": str(tmpl_path)}),
            ("tool", "read", {"path": str(existing_adr)}),
            ("tool", "write", {"path": str(new_adr), "content": ADR_0002_CONTENT}),
            "docs/adr/0002-use-parameterized-queries-and-vault.md 를 작성했습니다.",
        ],
        "SQL 파라미터 바인딩과 비밀 저장소 도입 결정을 ADR로 남겨줘",
        adr_work,
    )
    adr_results = llm_adr.tool_results()
    check(
        "5) skill({id: 'adr-writer'}) 호출 시 본문 마커와 <skill_files> 내 adr-template.md 경로 반환",
        proc_adr.returncode == 0
        and any(
            "[ADR-WRITER-SKILL-BODY]" in r and "adr-template.md" in r and "<skill_files>" in r
            for r in adr_results
        ),
        f"rc={proc_adr.returncode}, res={str(adr_results[:1])[:400]}",
    )

    check(
        "6) 동봉 템플릿([ADR-TEMPLATE-V2])과 기존 0001 ADR 파일을 정상 열람",
        any("[ADR-TEMPLATE-V2]" in r for r in adr_results)
        and any("# 0001." in r for r in adr_results),
        f"adr_results_len={len(adr_results)}",
    )

    written_text = new_adr.read_text(encoding="utf-8") if new_adr.exists() else ""
    required_sections = ("# 0002.", "상태: Accepted", "## 맥락", "## 결정", "## 대안", "## 결과", "### 나쁜 점·감수할 것")
    check(
        "7) 신규 ADR 0002 파일이 템플릿 필수 섹션을 모두 갖추어 생성되고 기존 0001은 무변경 보존됨",
        new_adr.exists()
        and all(sec in written_text for sec in required_sections)
        and existing_adr.read_text(encoding="utf-8") == adr0001_before,
        f"exists={new_adr.exists()}, missing={[s for s in required_sections if s not in written_text]}",
    )

    # 8. 음성 케이스: 존재하지 않는 스킬 ID 호출 시 크래시 없이 오류 메시지 반환
    proc_bad, evs_bad, llm_bad = sb.run_scripted(
        [("tool", "skill", {"id": "nonexistent-skill-v2-19"}), "HANDLED-MISSING-SKILL"],
        "없는 스킬 불러와줘",
        HERE,
    )
    bad_tool_err = any(
        e.get("type") == "tool_use" and e.get("part", {}).get("state", {}).get("status") == "error"
        for e in evs_bad
    ) or any("not found" in r.lower() or "error" in r.lower() for r in llm_bad.tool_results())
    check(
        "8) 존재하지 않는 스킬 ID 호출 시 세션 크래시 없이 오류 상태로 처리됨",
        proc_bad.returncode == 0 and bad_tool_err,
        f"rc={proc_bad.returncode}, tool_results={llm_bad.tool_results()[:2]}",
    )

    # 9. 저장소 청결 확인: 예제 원본 docs/adr/ 및 sample/orders.py에 잔여 파일·변경 없음
    adr_after = sorted(p.name for p in (HERE / "docs" / "adr").glob("*.md"))
    check(
        "9) 검증 완료 후 예제 원본 저장소(docs/adr/, sample/orders.py)에 잔여 파일이나 변경 없음",
        adr_after == adr_before and ORDERS_PY.read_text(encoding="utf-8") == orders_before,
        f"before={adr_before}, after={adr_after}",
    )

finish()
