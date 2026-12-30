"""V2-17 검증: 세션 생성(--title/--file), 목록·아카이브 격리, 이어가기(--session/--continue), 분기(--fork), 내보내기, 통계, 삭제."""
import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import OpenCodeV2Sandbox, _parse_json, _parse_jsonl, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OpenCodeV2Sandbox("v2-17") as sb:
    # 저장소를 오염시키지 않도록 임시 워크스페이스에서 세션 수명주기 전체를 실행
    work = sb.root / "workspace"
    work.mkdir()
    ctx_file = work / "sample-context.txt"
    shutil.copy2(HERE / "sample-context.txt", ctx_file)

    script = [
        "TURN1-ACK: RELEASE_TAG=v2.6.7-rc1 확인했습니다.",
        "ARCHIVED-RUN-OK",
        "TURN2-CONTINUE-ACK",
        "TURN3-SESSION-ID-ACK",
        "TURN4-FORK-BRANCH-ACK",
    ]
    with FakeLLM(script=script) as llm:
        env = {"OPENCODE_CONFIG_CONTENT": json.dumps(llm.opencode_provider_config())}

        # 1. 비아카이브 세션 생성 (--title + --file 첨부)
        p1 = sb.opencode(
            [
                "run",
                "-m",
                "fake/echo",
                "--format",
                "json",
                "--auto",
                "--title",
                "Release Audit Session",
                "--file",
                str(ctx_file),
                "첨부된 릴리스 컨텍스트를 요약해줘 (MARKER-ALPHA-17)",
            ],
            work,
            extra_env=env,
        )
        evs1 = _parse_jsonl(p1.stdout)
        orig_sid = next((e.get("sessionID") for e in evs1 if e.get("sessionID")), None)
        req1_str = json.dumps(llm.main_requests()[0], ensure_ascii=False) if llm.main_requests() else ""
        check(
            "1) --title과 --file로 비아카이브 세션 생성 및 첨부 파일 내용 전달",
            p1.returncode == 0
            and bool(orig_sid)
            and "RELEASE_TAG=v2.6.7-rc1" in req1_str
            and "checkout-api" in req1_str,
            f"rc={p1.returncode}, sid={orig_sid}, err={p1.stderr[:250]}",
        )

        # 2. session list --format json에 생성된 세션이 노출됨
        p_list1 = sb.opencode(["session", "list", "--format", "json"], work)
        list1 = _parse_json(p_list1.stdout, p_list1.stderr) if p_list1.returncode == 0 else []
        check(
            "2) opencode session list --format json에 생성된 세션 ID와 제목 노출",
            p_list1.returncode == 0
            and any(s.get("id") == orig_sid and s.get("title") == "Release Audit Session" for s in list1),
            f"rc={p_list1.returncode}, list={list1}",
        )

        # 3. --archived 세션: export에 time.archived가 기록되고 --continue 대상에서 제외됨
        p_arch = sb.opencode(
            [
                "run",
                "-m",
                "fake/echo",
                "--format",
                "json",
                "--archived",
                "--auto",
                "--title",
                "CI Ephemeral Archived",
                "아카이브 실행",
            ],
            work,
            extra_env=env,
        )
        evs_arch = _parse_jsonl(p_arch.stdout)
        arch_sid = next((e.get("sessionID") for e in evs_arch if e.get("sessionID")), None)
        exp_orig_meta = _parse_json(sb.opencode(["session", "export", orig_sid or ""], work).stdout)
        exp_arch_meta = _parse_json(sb.opencode(["session", "export", arch_sid or ""], work).stdout)
        check(
            "3) --archived 세션은 export info.time.archived 타임스탬프가 기록되고 일반 세션에는 없음",
            p_arch.returncode == 0
            and bool(arch_sid)
            and "archived" in exp_arch_meta.get("info", {}).get("time", {})
            and "archived" not in exp_orig_meta.get("info", {}).get("time", {}),
            f"orig_time={exp_orig_meta.get('info', {}).get('time')}, arch_time={exp_arch_meta.get('info', {}).get('time')}",
        )

        # 4. --continue가 더 최근의 --archived 세션을 건너뛰고 비아카이브 세션(orig_sid)을 이어감
        p2 = sb.opencode(
            [
                "run",
                "-m",
                "fake/echo",
                "--format",
                "json",
                "--auto",
                "--continue",
                "두 번째 턴(--continue)입니다 (MARKER-BETA-17)",
            ],
            work,
            extra_env=env,
        )
        evs2 = _parse_jsonl(p2.stdout)
        sid2 = next((e.get("sessionID") for e in evs2 if e.get("sessionID")), None)
        req_turn2_str = json.dumps(llm.main_requests()[-1], ensure_ascii=False)
        check(
            "4) --continue가 최신 --archived 세션을 건너뛰고 orig_sid를 이어가며 1턴 문맥 유지",
            p2.returncode == 0
            and sid2 == orig_sid
            and sid2 != arch_sid
            and "MARKER-ALPHA-17" in req_turn2_str
            and "TURN1-ACK" in req_turn2_str,
            f"rc={p2.returncode}, orig={orig_sid}, arch={arch_sid}, sid2={sid2}",
        )

        # 5. --session <id>로 명시적 이어가기 및 이전 2턴 문맥 유지 확인
        p3 = sb.opencode(
            [
                "run",
                "-m",
                "fake/echo",
                "--format",
                "json",
                "--auto",
                "--session",
                orig_sid or "",
                "세 번째 턴(--session)입니다",
            ],
            work,
            extra_env=env,
        )
        evs3 = _parse_jsonl(p3.stdout)
        sid3 = next((e.get("sessionID") for e in evs3 if e.get("sessionID")), None)
        req_turn3_str = json.dumps(llm.main_requests()[-1], ensure_ascii=False)
        check(
            "5) --session <id>로 동일 세션 이어가기 및 2턴 문맥(MARKER-BETA-17) 유지",
            p3.returncode == 0 and sid3 == orig_sid and "MARKER-BETA-17" in req_turn3_str,
            f"rc={p3.returncode}, orig={orig_sid}, sid3={sid3}",
        )

        # 6. --session <id> --fork로 새 분기 세션 생성 및 이력 복제 확인
        p4 = sb.opencode(
            [
                "run",
                "-m",
                "fake/echo",
                "--format",
                "json",
                "--auto",
                "--session",
                orig_sid or "",
                "--fork",
                "분기 세션에서 대안 시나리오 탐색",
            ],
            work,
            extra_env=env,
        )
        evs4 = _parse_jsonl(p4.stdout)
        fork_sid = next((e.get("sessionID") for e in evs4 if e.get("sessionID")), None)
        req_fork_str = json.dumps(llm.main_requests()[-1], ensure_ascii=False)
        list_after_fork = _parse_json(sb.opencode(["session", "list", "--format", "json"], work).stdout)
        fork_entry = next((s for s in list_after_fork if s.get("id") == fork_sid), None)
        check(
            "6) --fork가 새 세션 ID·(fork #1) 제목을 생성하고 기존 대화 이력을 상속",
            p4.returncode == 0
            and bool(fork_sid)
            and fork_sid != orig_sid
            and fork_entry is not None
            and "(fork #1)" in str(fork_entry.get("title", ""))
            and "MARKER-ALPHA-17" in req_fork_str
            and "TURN1-ACK" in req_fork_str,
            f"rc={p4.returncode}, fork_sid={fork_sid}, entry={fork_entry}",
        )

        # 7. opencode session export <id> JSON 구조 검증
        p_exp = sb.opencode(["session", "export", orig_sid or ""], work)
        exported = _parse_json(p_exp.stdout, p_exp.stderr) if p_exp.returncode == 0 else {}
        exp_messages = exported.get("messages", [])
        check(
            "7) opencode session export <id>가 info와 messages를 포함한 완전한 JSON 출력",
            p_exp.returncode == 0
            and exported.get("info", {}).get("id") == orig_sid
            and len(exp_messages) >= 3
            and "MARKER-ALPHA-17" in json.dumps(exported, ensure_ascii=False),
            f"rc={p_exp.returncode}, keys={list(exported.keys())}, msgs={len(exp_messages)}",
        )

        # 8. opencode stats --json 사용량 집계 검증
        p_stats = sb.opencode(["stats", "--json"], work)
        stats = _parse_json(p_stats.stdout, p_stats.stderr) if p_stats.returncode == 0 else {}
        tokens = stats.get("tokens", {})
        check(
            "8) opencode stats --json이 세션·프롬프트·스텝·토큰 통계를 JSON으로 집계",
            p_stats.returncode == 0
            and stats.get("sessions", 0) >= 2
            and stats.get("prompts", 0) >= 4
            and stats.get("steps", 0) >= 4
            and tokens.get("input", 0) > 0
            and tokens.get("output", 0) > 0,
            f"rc={p_stats.returncode}, stats={str(stats)[:350]}",
        )

        # 9. opencode session delete <id> 삭제 및 분기 세션 보존 + 없는 ID 삭제 실패 검증
        p_del = sb.opencode(["session", "delete", orig_sid or ""], work)
        list_after_del = _parse_json(sb.opencode(["session", "list", "--format", "json"], work).stdout)
        p_del_missing = sb.opencode(["session", "delete", "ses_does_not_exist_999"], work)
        check(
            "9) session delete가 대상 세션만 제거(fork 보존)하며 존재하지 않는 ID 삭제는 실패",
            p_del.returncode == 0
            and not any(s.get("id") == orig_sid for s in list_after_del)
            and any(s.get("id") == fork_sid for s in list_after_del)
            and p_del_missing.returncode != 0,
            f"del_rc={p_del.returncode}, remaining={[s.get('id') for s in list_after_del]}, missing_rc={p_del_missing.returncode}",
        )

finish()
