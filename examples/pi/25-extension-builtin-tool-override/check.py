"""PI-25 검증: 내장 read 도구 오버라이드(경로 감옥·truncateHead 절단·감사 헤더) 및 --no-builtin-tools / --no-tools 비교."""
import sys

sys.dont_write_bytecode = True

import json
import os
import pathlib
import shutil

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
OUTSIDE_SECRET = "TOP-SECRET-OUTSIDE-WORKSPACE-8821"

with PiSandbox("pi-25") as sb:
    # 1. 임시 샌드박스 워크스페이스 + 외부 비밀 파일 + 심볼릭 링크 탈출 시나리오 구성
    ws = sb.root / "workspace"
    shutil.copytree(HERE / ".pi", ws / ".pi")
    shutil.copytree(HERE / "fixtures", ws / "fixtures")

    outside_file = sb.root / "outside-secret.txt"
    outside_file.write_text(f"SECRET={OUTSIDE_SECRET}\n", encoding="utf-8")

    symlink_escape = ws / "fixtures" / "escape-link.txt"
    if os.name != "nt":
        symlink_escape.symlink_to(outside_file)

    audit_log = sb.root / "read-audit.jsonl"
    env = {"PI_READ_AUDIT_LOG": str(audit_log)}

    script = [
        ("tool", "read", {"path": "fixtures/notes.txt"}),
        ("tool", "read", {"path": "../outside-secret.txt"}),
        ("tool", "read", {"path": str(outside_file)}),
    ]
    if os.name != "nt":
        script.append(("tool", "read", {"path": "fixtures/escape-link.txt"}))
    script.extend([
        ("tool", "read", {"path": "fixtures/large-log.txt"}),
        ("tool", "read", {"path": "fixtures/large-log.txt", "offset": 115, "limit": 10}),
        "READ-OVERRIDE-DONE",
    ])

    proc, _, llm = sb.run_scripted(
        script,
        "워크스페이스 파일과 대형 로그를 읽고 경로 경계를 점검해 줘",
        ws,
        approve=True,
        extra_env=env,
    )
    check("오버라이드된 read 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])

    req0 = llm.main_requests()[0] if llm.main_requests() else {}
    read_decl = next((t["function"] for t in req0.get("tools", []) if t.get("function", {}).get("name") == "read"), {})
    check(
        "모델에 선언된 read 도구 설명이 오버라이드 버전(path-jail/audit)으로 교체됨",
        "path-jail" in read_decl.get("description", "") and "audit header" in read_decl.get("description", ""),
        str(read_decl),
    )

    sys_text = json.dumps(req0.get("messages", [])[:1], ensure_ascii=False)
    check(
        "오버라이드 도구에 명시한 promptSnippet/promptGuidelines가 시스템 프롬프트에 반영됨",
        "jailed and audited read override" in sys_text and "strict path-jail confinement" in sys_text,
        sys_text[:600],
    )

    results = llm.tool_results()
    check(
        "정상 파일(fixtures/notes.txt) 읽기에 [AUDIT-READ ...] 헤더와 본문이 함께 반환됨",
        any(
            "[AUDIT-READ path=fixtures/notes.txt" in r
            and "truncated=false]" in r
            and "service: billing-api" in r
            for r in results
        ),
        str(results[:2])[:600],
    )

    check(
        "../ 상대 경로 탈출 및 절대 경로 외부 파일 읽기가 [read-jail]로 차단됨",
        any("[read-jail]" in r and "../outside-secret.txt" in r for r in results)
        and any("[read-jail]" in r and str(outside_file) in r for r in results),
        str(results)[:700],
    )

    if os.name != "nt":
        check(
            "워크스페이스 밖을 가리키는 symlink 탈출도 realpath 검사로 차단됨",
            any("[read-jail]" in r and "symlink" in r and "escape-link.txt" in r for r in results),
            str(results)[:700],
        )

    check(
        "차단된 외부 비밀값은 모델 요청 본문 어디에도 노출되지 않음",
        OUTSIDE_SECRET not in llm.all_text(),
    )

    large_first = next((r for r in results if "path=fixtures/large-log.txt lines=1-" in r), "")
    large_tail = next((r for r in results if "path=fixtures/large-log.txt lines=115-" in r), "")
    check(
        "대형 파일(120줄) 읽기 시 truncateHead 절단 안내가 붙고 120번 줄은 생략됨",
        "truncated=true]" in large_first
        and "[Output truncated:" in large_first
        and "LINE-001" in large_first
        and "END-MARKER-LINE-120" not in large_first,
        large_first[-500:],
    )
    check(
        "offset=115, limit=10 페이지네이션 호출로 마지막 줄(END-MARKER-LINE-120)을 정상 조회함",
        "truncated=false]" in large_tail and "END-MARKER-LINE-120" in large_tail,
        large_tail[-500:],
    )

    audit_records = (
        [json.loads(line) for line in audit_log.read_text(encoding="utf-8").splitlines() if line.strip()]
        if audit_log.exists()
        else []
    )
    check(
        "PI_READ_AUDIT_LOG(샌드박스 내 JSONL)에 allowed/blocked 이벤트가 모두 기록됨",
        any(r.get("event") == "allowed" and r.get("relPath") == "fixtures/notes.txt" for r in audit_records)
        and any(r.get("event") == "blocked" and r.get("reason") == "lexical-escape" for r in audit_records),
        str(audit_records)[:500],
    )

    # 2. --no-builtin-tools: 내장 도구(bash/edit/write)는 제거되고 확장 등록 도구(read 오버라이드 + workspace_info)만 노출!
    proc_nbt, _, llm_nbt = sb.run_scripted(
        [("tool", "workspace_info", {}), "NBT-DONE"],
        "사용 가능한 확장 도구만 호출해 줘",
        ws,
        approve=True,
        extra_args=["--no-builtin-tools"],
    )
    nbt_tools = llm_nbt.tool_names(llm_nbt.main_requests()[0]) if llm_nbt.main_requests() else []
    check(
        "--no-builtin-tools 실행 시 내장(bash/edit/write)은 제외되고 확장 도구(read, workspace_info)만 노출됨",
        proc_nbt.returncode == 0
        and nbt_tools == ["read", "workspace_info"]
        and any("billing-api" not in r and "readLimits" in r for r in llm_nbt.tool_results()),
        f"rc={proc_nbt.returncode} tools={nbt_tools} results={llm_nbt.tool_results()}",
    )

    # 3. --no-tools: pi 1.11.0에서는 내장 도구 + 확장 도구 전체 비활성화(LLM 요청의 tools 미전달)
    proc_nt, _, llm_nt = sb.run_scripted(
        ["NT-DONE"],
        "도구 없이 답해 줘",
        ws,
        approve=True,
        extra_args=["--no-tools"],
    )
    nt_tools = llm_nt.requests[0].get("tools") if llm_nt.requests else "NO_REQ"
    check(
        "--no-tools 실행 시 내장·확장 도구가 모두 비활성화되어 모델에 도구 목록이 전달되지 않음",
        proc_nt.returncode == 0 and not nt_tools,
        f"rc={proc_nt.returncode} tools={nt_tools}",
    )

    # 4. --no-approve(비신뢰 프로젝트): 확장이 로드되지 않아 내장 read가 [AUDIT-READ] 헤더 없이 동작함
    proc_untrusted, _, llm_untrusted = sb.run_scripted(
        [("tool", "read", {"path": "fixtures/notes.txt"}), "UNTRUSTED-DONE"],
        "notes 읽기",
        ws,
        approve=False,
    )
    untrusted_results = llm_untrusted.tool_results()
    check(
        "--no-approve 시 프로젝트 확장이 무시되어 내장 read가 [AUDIT-READ] 헤더 없이 실행됨",
        proc_untrusted.returncode == 0
        and any("service: billing-api" in r and "[AUDIT-READ" not in r for r in untrusted_results),
        str(untrusted_results)[:500],
    )

finish()
