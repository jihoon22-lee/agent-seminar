"""OMP-19 검증: checkpoint/rewind 컨텍스트 되감기 및 세션 수명주기·머신 간 이관 CLI 전체 검증."""
import base64
import json
import pathlib
import re
import shutil
import sys
import tarfile
import uuid

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import OmpSandbox, _parse_json, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"

BASE_FLAGS = [
    "-p",
    "--mode", "json",
    "--no-lsp",
    "--no-title",
    "--no-judge",
    "--no-spotlight",
    "--offline",
    "--model", "fake/echo",
    "--tools", "read,write,checkpoint,rewind",
]

with OmpSandbox("omp-19") as sb:
    # 1. 프로젝트 설정 확인
    cfg = sb.config_list(HERE)
    check(
        "1) .omp/config.yml에서 checkpoint.enabled=true 활성화 확인",
        cfg.get("checkpoint.enabled", {}).get("value") is True,
        str(cfg.get("checkpoint.enabled")),
    )

    # 2. [네거티브] checkpoint.enabled=false일 때 --tools read,checkpoint,rewind는 exit code 2로 거부
    neg_ws = sb.root / "disabled-ws"
    neg_ws.mkdir()
    sb.write_config("checkpoint:\n  enabled: false\n")
    p_dis, _, _ = sb.run_scripted(
        ["NOPE"],
        "hi",
        neg_ws,
        extra_args=["--tools", "read,checkpoint,rewind"],
    )
    check(
        "2) [네거티브] checkpoint.enabled=false에서 checkpoint/rewind 요청 시 exit code 2 + unavailable 오류",
        p_dis.returncode == 2
        and "checkpoint" in p_dis.stderr
        and "rewind" in p_dis.stderr,
        f"rc={p_dis.returncode} stderr={p_dis.stderr[:250]}",
    )
    sb.write_config("checkpoint:\n  enabled: true\n")

    # 격리 워크스페이스 준비 (Machine A / Machine B)
    ws_a = sb.root / "machine-a-workspace"
    ws_b = sb.root / "machine-b-workspace"
    agent_b = sb.root / "machine-b-agent"
    ws_a.mkdir()
    ws_b.mkdir()
    agent_b.mkdir()
    shutil.copy2(FIXTURES / "incident-log.txt", ws_a / "incident-log.txt")

    # 3. checkpoint -> read(incident-log.txt) -> rewind(concise report): 중간 노이즈 제거 & 리포트 보존
    p_cp, _, llm_cp = sb.run_scripted(
        [
            ("tool", "checkpoint", {"goal": "Find root cause error code inside incident-log.txt"}),
            ("tool", "read", {"path": "incident-log.txt"}),
            ("tool", "rewind", {"report": "Root cause confirmed: ROOT_CAUSE_CODE=E_CONN_POOL_EXHAUSTED on checkout."}),
            "INCIDENT-SUMMARY-DONE",
        ],
        "장애 로그에서 근본 원인 코드를 찾아 요약해줘",
        ws_a,
        extra_args=["--tools", "read,write,checkpoint,rewind"],
    )
    reqs = llm_cp.main_requests()
    req2_text = json.dumps(reqs[2]["messages"], ensure_ascii=False) if len(reqs) > 2 else ""
    req3_text = json.dumps(reqs[3]["messages"], ensure_ascii=False) if len(reqs) > 3 else ""
    req2_len = len(reqs[2]["messages"]) if len(reqs) > 2 else 0
    req3_len = len(reqs[3]["messages"]) if len(reqs) > 3 else 0
    check(
        "3) checkpoint -> read -> rewind: 탐색 중 노이즈가 컨텍스트에서 제거되고 요약 리포트만 남음",
        p_cp.returncode == 0
        and len(reqs) == 4
        and "VERBOSE_DEBUG_NOISE_01" in req2_text
        and "VERBOSE_DEBUG_NOISE_01" not in req3_text
        and "ROOT_CAUSE_CODE=E_CONN_POOL_EXHAUSTED" in req3_text
        and req3_len < req2_len,
        f"rc={p_cp.returncode} reqs={len(reqs)} lens=({req2_len}->{req3_len})",
    )

    # 4. [엣지] 체크포인트 전 rewind 거부, 중첩 checkpoint 금지, 완료 후 중복 rewind 거부
    p_no_cp, _, llm_no_cp = sb.run_scripted(
        [("tool", "rewind", {"report": "no checkpoint yet"}), "NO-CP-DONE"],
        "체크포인트 없이 rewind 시도",
        ws_a,
        extra_args=["--tools", "read,checkpoint,rewind"],
    )
    p_nested, _, llm_nested = sb.run_scripted(
        [
            ("tool", "checkpoint", {"goal": "outer investigation"}),
            ("tool", "checkpoint", {"goal": "nested forbidden"}),
            ("tool", "rewind", {"report": "outer done"}),
            ("tool", "rewind", {"report": "extra rewind after already completed"}),
            "GUARDS-DONE",
        ],
        "체크포인트 가드 엣지 케이스 검증",
        ws_a,
        extra_args=["--tools", "read,checkpoint,rewind"],
    )
    no_cp_res = llm_no_cp.tool_results()
    guard_res = llm_nested.tool_results()
    check(
        "4) [엣지] 비활성 rewind('No active checkpoint'), 중첩 checkpoint('already active'), 중복 rewind('already completed') 모두 차단",
        p_no_cp.returncode == 0
        and any("No active checkpoint" in r for r in no_cp_res)
        and p_nested.returncode == 0
        and any("Checkpoint already active" in r for r in guard_res)
        and any("Checkpoint already completed" in r for r in guard_res),
        f"no_cp={no_cp_res} nested={guard_res}",
    )

    # 5~12. 세션 저장·재개·포크·HTML 내보내기·pack/unpack·moved·lease 전체 수명주기
    sid = str(uuid.uuid4())
    unknown_sid = "00000000-0000-0000-0000-000000000000"

    with FakeLLM() as llm_sess:
        models_yml = llm_sess.omp_models_yml()
        sb.write_models(models_yml)
        (agent_b / "models.yml").write_text(models_yml, encoding="utf-8")

        # 5. --session-id <uuid>: 지정 UUID로 세션 파일 저장
        (agent_b / "config.yml").write_text("checkpoint:\n  enabled: true\n", encoding="utf-8")
        llm_sess.script = ["TURN1-SAVED-ON-A"]
        p_s1 = sb.omp([*BASE_FLAGS, "--session-id", sid, "ALPHA_MEMORY_SEED_19"], ws_a)
        sess_files_1 = list((sb.agent_dir / "sessions").rglob(f"*{sid}*.jsonl"))
        check(
            "5) --session-id <uuid>가 지정 UUID를 포함한 영속 .jsonl 세션 파일을 생성함",
            p_s1.returncode == 0 and len(sess_files_1) == 1,
            f"rc={p_s1.returncode} files={sess_files_1} err={p_s1.stderr[:200]}",
        )
        sess_a = sess_files_1[0]

        # 6. --continue: 직전 세션 이어쓰기 (이전 턴 프롬프트가 FakeLLM 요청에 포함됨)
        llm_sess.script = ["TURN2-CONTINUED-ON-A"]
        llm_sess.requests.clear()
        p_cont = sb.omp([*BASE_FLAGS, "--continue", "BETA_FOLLOWUP_19"], ws_a)
        check(
            "6) --continue로 직전 세션을 이어 실행하며 Turn 1 기록(ALPHA_MEMORY_SEED_19)이 컨텍스트에 전달됨",
            p_cont.returncode == 0
            and "ALPHA_MEMORY_SEED_19" in llm_sess.all_text()
            and "BETA_FOLLOWUP_19" in llm_sess.all_text(),
            f"rc={p_cont.returncode} err={p_cont.stderr[:200]}",
        )

        # 7. --fork <uuid>: 기존 히스토리를 유지한 채 새 세션 파일로 분기
        before_fork = len(list((sb.agent_dir / "sessions").rglob("*.jsonl")))
        llm_sess.script = ["TURN3-FORKED-BRANCH"]
        llm_sess.requests.clear()
        p_fork = sb.omp([*BASE_FLAGS, "--fork", sid, "GAMMA_FORK_BRANCH_19"], ws_a)
        after_fork = len(list((sb.agent_dir / "sessions").rglob("*.jsonl")))
        check(
            "7) --fork <uuid>가 기존 대화 맥락을 계승한 별도 분기 세션(.jsonl +1)을 생성함",
            p_fork.returncode == 0
            and after_fork == before_fork + 1
            and "BETA_FOLLOWUP_19" in llm_sess.all_text(),
            f"rc={p_fork.returncode} count={before_fork}->{after_fork}",
        )

        # 8. --export <session.jsonl> <export.html>: HTML 트랜스크립트 내보내기 (base64 session-data 검증)
        html_out = sb.root / "session-export.html"
        p_exp = sb.omp(["--export", str(sess_a), str(html_out)], ws_a)
        html_body = html_out.read_text(encoding="utf-8") if html_out.exists() else ""
        b64_match = re.search(r'id="session-data"[^>]*>([^<]+)<', html_body)
        decoded_export = (
            json.loads(base64.b64decode(b64_match.group(1).strip()).decode("utf-8"))
            if b64_match
            else {}
        )
        decoded_text = json.dumps(decoded_export, ensure_ascii=False)
        check(
            "8) --export <session> <out.html>이 base64 session-data에 세션 ID와 대화 내역을 담아 HTML을 생성함",
            p_exp.returncode == 0
            and html_out.exists()
            and "<html" in html_body.lower()
            and decoded_export.get("header", {}).get("id") == sid
            and "ALPHA_MEMORY_SEED_19" in decoded_text
            and "BETA_FOLLOWUP_19" in decoded_text,
            f"rc={p_exp.returncode} exists={html_out.exists()} has_b64={bool(b64_match)} id={decoded_export.get('header', {}).get('id')}",
        )

        # 9. omp session pack <session> <archive.tar>: 이관 아카이브 패키징
        archive_tar = sb.root / "handoff-session.tar"
        p_pack = sb.omp(["session", "pack", str(sess_a), str(archive_tar)], ws_a)
        tar_members: list[str] = []
        if archive_tar.exists():
            with tarfile.open(archive_tar, "r") as tf:
                tar_members = tf.getnames()
        check(
            "9) omp session pack이 세션 JSONL을 포함한 유효한 .tar 아카이브를 생성함",
            p_pack.returncode == 0
            and archive_tar.exists()
            and archive_tar.stat().st_size > 0
            and any(m.endswith(".jsonl") for m in tar_members),
            f"rc={p_pack.returncode} members={tar_members}",
        )

        # 10. omp session unpack <archive.tar> --cwd <ws_b> (Machine B 별도 PI_CODING_AGENT_DIR) + 재개 확인
        env_b = {"PI_CODING_AGENT_DIR": str(agent_b)}
        p_unpack = sb.omp(["session", "unpack", str(archive_tar), "--cwd", str(ws_b)], ws_b, extra_env=env_b)
        unpacked_path = pathlib.Path(p_unpack.stdout.strip()) if p_unpack.stdout.strip() else pathlib.Path("")
        llm_sess.script = ["TURN-RESUMED-ON-MACHINE-B"]
        llm_sess.requests.clear()
        p_res_b = sb.omp([*BASE_FLAGS, "--resume", sid, "DELTA_ON_MACHINE_B_19"], ws_b, extra_env=env_b)
        check(
            "10) omp session unpack --cwd <ws_b>로 머신 B에 복원 후 --resume 시 머신 A 대화 이력이 그대로 이어짐",
            p_unpack.returncode == 0
            and unpacked_path.exists()
            and str(agent_b) in str(unpacked_path)
            and p_res_b.returncode == 0
            and "ALPHA_MEMORY_SEED_19" in llm_sess.all_text()
            and "BETA_FOLLOWUP_19" in llm_sess.all_text(),
            f"unpack_rc={p_unpack.returncode} path={unpacked_path} resume_rc={p_res_b.returncode}",
        )

        # 11. omp session moved <sess_a> --to cloud -> departed 마커 기록 + 원본 재개 시 자동 포크!
        p_moved = sb.omp(["session", "moved", str(sess_a), "--to", "cloud"], ws_a)
        tail_entry = json.loads(sess_a.read_text(encoding="utf-8").splitlines()[-1])
        before_stale_resume = len(list((sb.agent_dir / "sessions").rglob("*.jsonl")))
        llm_sess.script = ["FORKED-FROM-STALE-A"]
        llm_sess.requests.clear()
        p_res_stale = sb.omp([*BASE_FLAGS, "--resume", sid, "RESUME_AFTER_MOVED_19"], ws_a)
        after_stale_resume = len(list((sb.agent_dir / "sessions").rglob("*.jsonl")))
        check(
            "11) omp session moved --to cloud가 departed 마커를 기록하고, 이후 로컬 재개 시 자동으로 새 세션으로 포크함",
            p_moved.returncode == 0
            and tail_entry.get("customType") == "session-transfer"
            and tail_entry.get("details", {}).get("kind") == "departed"
            and tail_entry.get("details", {}).get("to") == "cloud"
            and p_res_stale.returncode == 0
            and after_stale_resume == before_stale_resume + 1,
            f"moved_rc={p_moved.returncode} tail={tail_entry} count={before_stale_resume}->{after_stale_resume}",
        )

        # 12. omp session lease --json: 실행 중이지 않은 세션 ID의 소유권(held/unknown) 조회
        p_lease = sb.omp(["session", "lease", "--json", "--", sid, unknown_sid], ws_a)
        lease_data = _parse_json(p_lease.stdout, p_lease.stderr) if p_lease.returncode == 0 else {}
        check(
            "12) omp session lease --json이 {held: [], unknown: []} 형식의 비점유 소유권 상태를 반환함",
            p_lease.returncode == 0
            and isinstance(lease_data.get("held"), list)
            and isinstance(lease_data.get("unknown"), list)
            and sid not in lease_data["held"],
            f"rc={p_lease.returncode} out={p_lease.stdout!r}",
        )

finish()
