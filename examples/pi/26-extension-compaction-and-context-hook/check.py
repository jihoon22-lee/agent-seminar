"""PI-26 검증: context 비파괴 프루닝, RPC compact + session_before_compact 커스텀 요약, appendEntry + getBranch 세션 재개 복원."""
import sys

sys.dont_write_bytecode = True

import json
import pathlib
import subprocess

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
SENTINEL = "OVERSIZED-PAYLOAD-SENTINEL-9911"


def send_rpc_and_wait(proc: subprocess.Popen[bytes], payload: dict, stop_pred) -> list[dict]:
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
    proc.stdin.flush()
    events: list[dict] = []
    while True:
        raw = proc.stdout.readline()
        if not raw:
            break
        line = raw.decode("utf-8", errors="replace").strip()
        if not line.startswith("{"):
            continue
        rec = json.loads(line)
        events.append(rec)
        if stop_pred(rec):
            break
    return events


with PiSandbox("pi-26") as sb:
    sdir = sb.session_dir

    # 1. 영속 세션 RPC 실행: 대용량 도구 결과 -> 후속 도구 호출 시 context 프루닝 -> 두 번째 턴 -> RPC compact
    script_run1 = [
        ("tool", "read", {"path": "fixtures/dump.txt"}),
        ("tool", "read", {"path": "fixtures/small.txt"}),
        "TURN-1-COMPLETE",
        "TURN-2-COMPLETE",
    ]
    with FakeLLM(script=script_run1) as llm1:
        sb.write_models(llm1.pi_models_json())
        proc = subprocess.Popen(
            [
                sb.bin,
                "--agent-dir", str(sb.agent_dir),
                "--session-dir", str(sdir),
                "--offline",
                "--approve",
                "--mode", "rpc",
                "--model", "fake/echo",
            ],
            cwd=str(HERE),
            env=sb.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            send_rpc_and_wait(
                proc,
                {"id": "p1", "type": "prompt", "message": "dump.txt와 small.txt를 차례로 읽어 줘"},
                lambda r: r.get("type") == "agent_settled",
            )
            send_rpc_and_wait(
                proc,
                {"id": "p2", "type": "prompt", "message": "지금까지 확인한 내용을 정리해 줘 " + ("review " * 25)},
                lambda r: r.get("type") == "agent_settled",
            )
            compact_events = send_rpc_and_wait(
                proc,
                {"id": "cmp-1", "type": "compact", "customInstructions": "retain billing risk notes"},
                lambda r: r.get("type") == "response" and r.get("id") == "cmp-1",
            )
        finally:
            if proc.stdin:
                proc.stdin.close()
            _, stderr_bytes = proc.communicate(timeout=20)
            stderr_text = stderr_bytes.decode("utf-8", errors="replace")

        check("1차 RPC 세션(도구 호출 + compact) 정상 종료", proc.returncode == 0, stderr_text[-400:])

        main_reqs = llm1.main_requests()
        check("1차 실행에서 총 4회의 모델 요청이 발생함(턴1 3회 + 턴2 1회)", len(main_reqs) == 4, f"count={len(main_reqs)}")

        req_after_dump = json.dumps(main_reqs[1], ensure_ascii=False) if len(main_reqs) > 1 else ""
        req_after_small = json.dumps(main_reqs[2], ensure_ascii=False) if len(main_reqs) > 2 else ""

        check(
            "최신 toolResult(dump.txt 직후 요청)에는 원본 페이로드(SENTINEL)가 그대로 전달됨",
            SENTINEL in req_after_dump and "[PRUNED-TOOL-RESULT" not in req_after_dump,
            req_after_dump[-500:],
        )
        check(
            "후속 도구 호출(small.txt) 이후 context 훅이 오래된 대용량 toolResult를 프루닝함(원본 제거 + 마커 주입)",
            SENTINEL not in req_after_small
            and "[PRUNED-TOOL-RESULT tool=read" in req_after_small
            and "SMALL-MARKER-2200" in req_after_small,
            req_after_small[-600:],
        )

        cmp_resp = next((e for e in compact_events if e.get("type") == "response" and e.get("id") == "cmp-1"), {})
        cmp_data = cmp_resp.get("data") or {}
        check(
            "RPC compact 명령이 session_before_compact 커스텀 요약과 details를 반환함",
            cmp_resp.get("success") is True
            and "[CUSTOM-COMPACTION-SUMMARY]" in str(cmp_data.get("summary", ""))
            and "retain billing risk notes" in str(cmp_data.get("summary", ""))
            and bool(cmp_data.get("firstKeptEntryId"))
            and cmp_data.get("details", {}).get("summarizer") == "seminar-custom-compactor",
            str(cmp_resp)[:600],
        )

    # 2. 영속 세션 JSONL 검사: compaction(fromHook=true), custom-state, 그리고 원본 toolResult 비파괴 보존 확인
    session_files = sorted(sdir.rglob("*.jsonl"))
    check("샌드박스 세션 디렉터리에 JSONL 파일 1개 생성됨", len(session_files) == 1, str(session_files))
    session_file = session_files[0]
    entries = [json.loads(line) for line in session_file.read_text(encoding="utf-8").splitlines() if line.strip()]

    compaction_entries = [e for e in entries if e.get("type") == "compaction"]
    custom_entries = [e for e in entries if e.get("type") == "custom" and e.get("customType") == "custom-state"]
    raw_session_text = session_file.read_text(encoding="utf-8")

    check(
        "세션 JSONL에 fromHook=true 커스텀 compaction 엔트리가 영속 저장됨",
        len(compaction_entries) == 1
        and compaction_entries[0].get("fromHook") is True
        and "[CUSTOM-COMPACTION-SUMMARY]" in compaction_entries[0].get("summary", ""),
        str(compaction_entries)[:500],
    )
    check(
        "세션 JSONL에 pi.appendEntry('custom-state', ...) 엔트리가 기록되고 최신 상태가 compactions=1임",
        len(custom_entries) >= 2 and custom_entries[-1].get("data", {}).get("compactionCount") == 1,
        str(custom_entries[-2:])[:500],
    )
    check(
        "context 훅은 비파괴적이므로 세션 JSONL 원본 기록에는 SENTINEL이 그대로 보존됨",
        SENTINEL in raw_session_text,
    )

    # 3. 2차 실행(--session): session_start가 getBranch()로 custom-state를 복원하고, 압축 요약이 LLM에 전달됨
    with FakeLLM(script=["RESUMED-BY-SESSION-OK"]) as llm2:
        sb.write_models(llm2.pi_models_json())
        p_resume = sb.pi(
            [
                "--agent-dir", str(sb.agent_dir),
                "--session-dir", str(sdir),
                "--session", str(session_file),
                "--offline",
                "--approve",
                "-p",
                "--mode", "json",
                "--model", "fake/echo",
                "세션 재개 후 이어서 작업하자",
            ],
            HERE,
        )
        check("2차 --session 재개 실행 정상 종료", p_resume.returncode == 0, p_resume.stderr[-400:])
        resume_req = json.dumps(llm2.main_requests()[0], ensure_ascii=False) if llm2.main_requests() else ""
        check(
            "--session 재개 시 session_start가 getBranch()로 custom-state(pruned=1, compactions=1, tools=read)를 복원함",
            "[CUSTOM-STATE restored=true pruned=1 compactions=1 fromExt=true tools=read]" in resume_req,
            resume_req[:700],
        )
        check(
            "--session 재개 요청의 대화 컨텍스트에 커스텀 compaction 요약이 주입됨",
            "[CUSTOM-COMPACTION-SUMMARY]" in resume_req and "retain billing risk notes" in resume_req,
            resume_req[-700:],
        )

    # 4. 3차 실행(--continue): 최근 세션 자동 이어쓰기에서도 getBranch() 상태 복원 확인
    with FakeLLM(script=["CONTINUED-OK"]) as llm3:
        sb.write_models(llm3.pi_models_json())
        p_cont = sb.pi(
            [
                "--agent-dir", str(sb.agent_dir),
                "--session-dir", str(sdir),
                "--continue",
                "--offline",
                "--approve",
                "-p",
                "--mode", "json",
                "--model", "fake/echo",
                "continue로 한 번 더 이어가기",
            ],
            HERE,
        )
        cont_req = json.dumps(llm3.main_requests()[0], ensure_ascii=False) if llm3.main_requests() else ""
        check(
            "3차 --continue 재개에서도 동일한 세션과 custom-state(restored=true, compactions=1)가 복원됨",
            p_cont.returncode == 0
            and "[CUSTOM-STATE restored=true pruned=1 compactions=1 fromExt=true tools=read]" in cont_req,
            f"rc={p_cont.returncode} stderr={p_cont.stderr[-300:]} req={cont_req[:500]}",
        )

finish()
