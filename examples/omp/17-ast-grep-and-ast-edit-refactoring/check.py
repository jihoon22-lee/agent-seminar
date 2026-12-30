"""OMP-17 검증: ast_grep 다중 언어 AST 검색(주석·문자열 제외) 및 ast_edit 2단계(reject/resolve) 리팩터링."""
import pathlib
import shutil
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"

# 1. 프로젝트 .omp/config.yml 로딩 및 기본 비활성 네거티브 테스트
with OmpSandbox("omp-17") as sb:
    proj_cfg = sb.config_list(HERE)
    check(
        "1) .omp/config.yml에서 astGrep.enabled=true, astEdit.enabled=true 활성화 확인",
        proj_cfg.get("astGrep.enabled", {}).get("value") is True
        and proj_cfg.get("astEdit.enabled", {}).get("value") is True,
        f"astGrep={proj_cfg.get('astGrep.enabled')} astEdit={proj_cfg.get('astEdit.enabled')}",
    )

    # 격리된 임시 워크스페이스 복사본 생성 (저장소 fixtures/는 절대 수정하지 않음)
    ws = sb.root / "workspace"
    shutil.copytree(FIXTURES, ws)
    py_file = ws / "billing.py"
    ts_file = ws / "logger.ts"
    orig_py = py_file.read_text(encoding="utf-8")
    orig_ts = ts_file.read_text(encoding="utf-8")

    # 프로젝트 설정을 격리 워크스페이스에도 배치
    (ws / ".omp").mkdir()
    shutil.copy2(HERE / ".omp" / "config.yml", ws / ".omp" / "config.yml")

    # 2. [네거티브] 두 도구가 비활성화된 환경에서 --tools read,ast_grep,ast_edit 요청 시 exit code 2로 즉시 실패
    neg_ws = sb.root / "disabled-ws"
    neg_ws.mkdir()
    sb.write_config("astGrep:\n  enabled: false\nastEdit:\n  enabled: false\n")
    p_disabled, _, _ = sb.run_scripted(
        ["SHOULD-NOT-RUN"],
        "hi",
        neg_ws,
        extra_args=["--tools", "read,ast_grep,ast_edit"],
    )
    check(
        "2) [네거티브] astGrep/astEdit 비활성 상태에서 --tools 요청 시 exit code 2 + unavailable 오류",
        p_disabled.returncode == 2
        and "ast_grep" in p_disabled.stderr
        and "ast_edit" in p_disabled.stderr,
        f"rc={p_disabled.returncode} stderr={p_disabled.stderr[:300]}",
    )
    # 전역 설정 원복 (ws/.omp/config.yml이 활성화 담당)
    sb.write_config("")

    # 3. FakeLLM 도구 스키마 검증 + 다중 언어 ast_grep 실행
    p_grep, _, llm_grep = sb.run_scripted(
        [
            ("tool", "ast_grep", {"pat": "legacy_charge($USER, $AMT)", "path": str(py_file), "lang": "python"}),
            ("tool", "ast_grep", {"pat": "console.log($$$ARGS)", "path": str(ts_file)}),
            "AST-GREP-DONE",
        ],
        "Python과 TypeScript 파일에서 대상 호출을 AST로 검색해줘",
        ws,
        extra_args=["--tools", "read,ast_grep,ast_edit"],
    )
    reqs_grep = llm_grep.main_requests()
    tool_map = {t["function"]["name"]: t["function"]["parameters"] for t in (reqs_grep[0].get("tools", []) if reqs_grep else [])}
    check(
        "3) ast_grep / ast_edit / resolve / reject 도구 스키마가 정확한 필수 파라미터로 노출됨",
        p_grep.returncode == 0
        and {"ast_grep", "ast_edit", "resolve", "reject"} <= set(tool_map)
        and "pat" in tool_map["ast_grep"].get("required", [])
        and set(tool_map["ast_edit"].get("required", [])) == {"ops", "paths"}
        and "reason" in tool_map["resolve"].get("required", [])
        and "reason" in tool_map["reject"].get("required", []),
        f"tools={sorted(tool_map)}",
    )

    grep_results = llm_grep.tool_results()
    py_res = grep_results[0] if len(grep_results) > 0 else ""
    ts_res = grep_results[1] if len(grep_results) > 1 else ""

    check(
        "4) Python ast_grep: 실제 legacy_charge 호출 2건만 캡처(USER/AMT)하고 주석·문자열은 무시",
        "legacy_charge(primary_user, 1500)" in py_res
        and 'legacy_charge("guest", 200 + bonus)' in py_res
        and "AMT=1500" in py_res
        and "USER=primary_user" in py_res
        and "comment_user" not in py_res
        and "doc_user" not in py_res,
        py_res,
    )

    check(
        "5) TypeScript ast_grep: 실제 console.log 호출 2건만 캡처하고 //·/* */ 주석 및 문자열 리터럴 무시",
        'console.log("audit-start", actor)' in ts_res
        and "console.log(actor, action, Date.now())" in ts_res
        and "line-comment-decoy" not in ts_res
        and "block-comment-decoy" not in ts_res
        and "string-literal-decoy" not in ts_res,
        ts_res,
    )

    # 4. ast_edit 2단계 워크플로 (1) preview + reject -> 파일 무변경 확인
    p_rej, _, llm_rej = sb.run_scripted(
        [
            (
                "tool",
                "ast_edit",
                {
                    "ops": [{"pat": "legacy_charge($USER, $AMT)", "out": "charge_v2(user=$USER, amount=$AMT)"}],
                    "paths": [str(py_file)],
                },
            ),
            ("tool", "reject", {"reason": "Preview verified; discarding test proposal before real apply."}),
            "REJECT-DONE",
        ],
        "미리보기 후 거절 테스트",
        ws,
        extra_args=["--tools", "read,ast_grep,ast_edit"],
    )
    rej_results = llm_rej.tool_results()
    staged_msg = rej_results[0] if len(rej_results) > 0 else ""
    discard_msg = rej_results[1] if len(rej_results) > 1 else ""

    check(
        "6) ast_edit 호출 직후에는 즉시 파일을 쓰지 않고 diff 미리보기 proposal만 스테이징함",
        p_rej.returncode == 0
        and "Staged as a proposal" in staged_msg
        and "files NOT modified yet" in staged_msg
        and "charge_v2(user=primary_user, amount=1500)" in staged_msg,
        staged_msg,
    )

    check(
        "7) reject 호출로 스테이징된 AST 변경안을 폐기하면 billing.py가 바이트 단위로 원본과 동일함",
        "Discarded:" in discard_msg and py_file.read_text(encoding="utf-8") == orig_py,
        f"discard={discard_msg!r}",
    )

    # 5. ast_edit + resolve: Python 실제 리팩터링 적용 확인
    p_py_edit, _, llm_py_edit = sb.run_scripted(
        [
            (
                "tool",
                "ast_edit",
                {
                    "ops": [{"pat": "legacy_charge($USER, $AMT)", "out": "charge_v2(user=$USER, amount=$AMT)"}],
                    "paths": [str(py_file)],
                },
            ),
            ("tool", "resolve", {"reason": "All 2 real Python call sites match target signature while comments/strings stay intact."}),
            "PY-EDIT-DONE",
        ],
        "Python legacy_charge를 charge_v2로 구조 치환해줘",
        ws,
        extra_args=["--tools", "read,ast_grep,ast_edit"],
    )
    py_after = py_file.read_text(encoding="utf-8")
    py_resolve_msg = llm_py_edit.tool_results()[1] if len(llm_py_edit.tool_results()) > 1 else ""
    check(
        "8) Python ast_edit + resolve: 실제 호출 2곳만 charge_v2로 치환되고 주석·문자열·def 선언은 보존됨",
        p_py_edit.returncode == 0
        and "Applied 2 replacements in 1 file." in py_resolve_msg
        and "first = charge_v2(user=primary_user, amount=1500)" in py_after
        and 'second = charge_v2(user="guest", amount=200 + bonus)' in py_after
        and "# legacy_charge(comment_user, 999)" in py_after
        and '"Do not call legacy_charge(doc_user, 0) directly"' in py_after
        and "def legacy_charge(" in py_after,
        f"resolve={py_resolve_msg!r}\n{py_after}",
    )

    # 6. ast_edit + resolve: TypeScript 실제 리팩터링 적용 확인
    p_ts_edit, _, llm_ts_edit = sb.run_scripted(
        [
            (
                "tool",
                "ast_edit",
                {
                    "ops": [{"pat": "console.log($$$ARGS)", "out": "auditLogger.info($$$ARGS)"}],
                    "paths": [str(ts_file)],
                },
            ),
            ("tool", "resolve", {"reason": "Replacing live console.log statements with auditLogger.info while preserving comments."}),
            "TS-EDIT-DONE",
        ],
        "TypeScript console.log를 auditLogger.info로 치환해줘",
        ws,
        extra_args=["--tools", "read,ast_grep,ast_edit"],
    )
    ts_after = ts_file.read_text(encoding="utf-8")
    ts_resolve_msg = llm_ts_edit.tool_results()[1] if len(llm_ts_edit.tool_results()) > 1 else ""
    check(
        "9) TypeScript ast_edit + resolve: 실제 console.log 2곳만 auditLogger.info로 치환되고 주석·문자열 보존",
        p_ts_edit.returncode == 0
        and "Applied 2 replacements in 1 file." in ts_resolve_msg
        and 'auditLogger.info("audit-start", actor);' in ts_after
        and "auditLogger.info(actor, action, Date.now());" in ts_after
        and '// console.log("line-comment-decoy")' in ts_after
        and '/* console.log("block-comment-decoy")' in ts_after
        and "\"console.log('string-literal-decoy')\"" in ts_after
        and ts_after != orig_ts,
        f"resolve={ts_resolve_msg!r}\n{ts_after}",
    )

    # 7. [엣지 케이스] 매칭 0건인 패턴은 오류 없이 clean empty 결과 반환
    p_zero, _, llm_zero = sb.run_scripted(
        [
            ("tool", "ast_grep", {"pat": "nonexistent_symbol($X)", "path": str(py_file), "lang": "python"}),
            (
                "tool",
                "ast_edit",
                {
                    "ops": [{"pat": "nonexistent_symbol($X)", "out": "other($X)"}],
                    "paths": [str(py_file)],
                },
            ),
            "ZERO-DONE",
        ],
        "없는 패턴 검색 및 치환",
        ws,
        extra_args=["--tools", "read,ast_grep,ast_edit"],
    )
    zero_res = llm_zero.tool_results()
    check(
        "10) [엣지] 매칭 0건 패턴 -> ast_grep 'No matches found', ast_edit 'No replacements made' 정상 반환",
        p_zero.returncode == 0
        and zero_res == ["No matches found", "No replacements made"]
        and py_file.read_text(encoding="utf-8") == py_after,
        f"rc={p_zero.returncode} res={zero_res}",
    )

finish()
