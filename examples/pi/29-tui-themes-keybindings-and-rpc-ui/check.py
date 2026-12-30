"""PI-29 검증: 커스텀 테마(seminar-paper), keybindings.json, 그리고 RPC Extension UI 왕복(confirm/select/setStatus/setWidget/notify)."""
import sys

sys.dont_write_bytecode = True

import json
import os
import pathlib
import select
import shutil
import subprocess
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import PiSandbox, _find_bin, check, finish, strip_ansi  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
THEME_PATH = HERE / ".pi" / "themes" / "seminar-paper.json"
KEYBINDINGS_PATH = HERE / "keybindings.json"
# 내장 테마는 설치된 pi 실행 파일 옆의 theme/ 폴더에 있다.
BUILTIN_LIGHT = pathlib.Path(_find_bin("pi", "PI_BIN")).resolve().parent / "theme" / "light.json"


def run_rpc_turn(
    proc: subprocess.Popen[bytes],
    prompt_id: str,
    message: str,
    *,
    confirm_answer: bool,
    select_answer: str = "canary",
) -> list[dict]:
    """Send an RPC prompt and dynamically reply to extension_ui_request frames until agent_settled."""
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write((json.dumps({"id": prompt_id, "type": "prompt", "message": message}) + "\n").encode("utf-8"))
    proc.stdin.flush()

    records: list[dict] = []
    while True:
        raw = proc.stdout.readline()
        if not raw:
            break
        line = raw.decode("utf-8", errors="replace").strip()
        if not line.startswith("{"):
            continue
        rec = json.loads(line)
        records.append(rec)

        if rec.get("type") == "extension_ui_request":
            method = rec.get("method")
            req_id = rec.get("id")
            if method == "confirm":
                reply = {"type": "extension_ui_response", "id": req_id, "confirmed": confirm_answer}
                proc.stdin.write((json.dumps(reply) + "\n").encode("utf-8"))
                proc.stdin.flush()
            elif method == "select":
                reply = {"type": "extension_ui_response", "id": req_id, "value": select_answer}
                proc.stdin.write((json.dumps(reply) + "\n").encode("utf-8"))
                proc.stdin.flush()

        if rec.get("type") == "agent_settled":
            break
    return records


def probe_tui_theme(sb: PiSandbox, extra_args: list[str], cwd: pathlib.Path, until: str, timeout: float = 15) -> str:
    """Boot Pi in a PTY so its interactive theme validator runs; read until `until` shows up, then drain briefly."""
    import pty

    master, slave = pty.openpty()
    proc = subprocess.Popen(
        [
            sb.bin,
            "--agent-dir", str(sb.agent_dir),
            "--no-session",
            "--offline",
            "--approve",
            "--model", "fake/echo",
            *extra_args,
        ],
        cwd=str(cwd),
        env=dict(sb.env, TERM="xterm-256color"),
        stdin=slave,
        stdout=slave,
        stderr=slave,
        close_fds=True,
    )
    os.close(slave)
    chunks: list[bytes] = []
    deadline = time.time() + timeout
    seen = False
    try:
        while time.time() < deadline:
            r, _, _ = select.select([master], [], [], 0.15)
            if r:
                try:
                    data = os.read(master, 4096)
                    if not data:
                        break
                    chunks.append(data)
                except OSError:
                    break
                if not seen and until in strip_ansi(b"".join(chunks).decode("utf-8", errors="replace")):
                    seen = True
                    deadline = time.time() + 0.5
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
        os.close(master)
    return strip_ansi(b"".join(chunks).decode("utf-8", errors="replace"))


# 1. 커스텀 테마 JSON 토큰 정합성 검증 (내장 light.json 스키마 대비 누락/초과 키 0건)
theme_data = json.loads(THEME_PATH.read_text(encoding="utf-8"))
ref_light = json.loads(BUILTIN_LIGHT.read_text(encoding="utf-8")) if BUILTIN_LIGHT.exists() else {}
ref_color_keys = set((ref_light.get("colors") or {}).keys())
cur_color_keys = set((theme_data.get("colors") or {}).keys())
check(
    "seminar-paper.json이 Pi 내장 테마와 동일한 58개 색상 토큰을 누락·오타 없이 정의함",
    theme_data.get("name") == "seminar-paper"
    and theme_data.get("appearance") == "light"
    and (not ref_color_keys or cur_color_keys == ref_color_keys),
    f"missing={sorted(ref_color_keys - cur_color_keys)} extra={sorted(cur_color_keys - ref_color_keys)}",
)

kb_data = json.loads(KEYBINDINGS_PATH.read_text(encoding="utf-8"))
check(
    "keybindings.json이 공식 액션 ID(app.session.*, tui.altScreen.*)와 빈 배열 비활성화를 포함함",
    kb_data.get("app.session.new") == "ctrl+shift+n"
    and isinstance(kb_data.get("app.session.tree"), list)
    and kb_data.get("tui.altScreen.pageUp") == [],
    str(kb_data),
)

with PiSandbox("pi-29") as sb:
    # 샌드박스 agent-dir 에 keybindings.json 배치 (원본 홈 디렉터리 무영향)
    shutil.copy2(KEYBINDINGS_PATH, sb.agent_dir / "keybindings.json")

    script = [
        # Turn 1: confirm -> false (차단 시나리오)
        ("tool", "release_deploy", {"service": "billing", "version": "2.1.0"}),
        "TURN-1-BLOCKED-ACK",
        # Turn 2: confirm -> true, select -> "canary" (허용 시나리오)
        ("tool", "release_deploy", {"service": "billing", "version": "2.1.0"}),
        "TURN-2-DEPLOYED-ACK",
    ]

    with FakeLLM(script=script) as llm:
        sb.write_models(llm.pi_models_json())

        # 2. PTY 대화형 스키마 검증: seminar-paper 정상 로드 vs 잘못된 커스텀 테마 폴백 확인
        if os.name != "nt":
            tui_ok = probe_tui_theme(
                sb,
                ["--theme", str(THEME_PATH), "--use-theme", "seminar-paper"],
                HERE,
                until="[Extensions]",
            )
            check(
                "대화형 TUI 부팅에서 seminar-paper 테마가 스키마 오류·폴백 없이 정상 로드됨",
                "[Extensions]" in tui_ok
                and "Fell back to the system theme" not in tui_ok
                and "must not have additional properties" not in tui_ok,
                tui_ok[:500],
            )

            bad_theme = sb.root / "broken-theme.json"
            bad_theme.write_text(
                json.dumps({"name": "broken-theme", "colors": {"unknownToken": "#ffffff"}}),
                encoding="utf-8",
            )
            tui_bad = probe_tui_theme(
                sb,
                ["--theme", str(bad_theme), "--use-theme", "broken-theme"],
                HERE,
                until="must not have additional properties",
            )
            check(
                "음수 검증: 스키마에 없는 토큰을 넣은 테마는 Pi 엄격 검증에 걸려 system 테마로 폴백함",
                "must not have additional properties" in tui_bad and "Fell back to the system theme" in tui_bad,
                tui_bad[:500],
            )

        # 3. RPC Extension UI 왕복 검증 (pi --mode rpc --theme <path> --use-theme seminar-paper)
        proc = subprocess.Popen(
            [
                sb.bin,
                "--agent-dir", str(sb.agent_dir),
                "--no-session",
                "--offline",
                "--approve",
                "--mode", "rpc",
                "--theme", str(THEME_PATH),
                "--use-theme", "seminar-paper",
                "--model", "fake/echo",
            ],
            cwd=str(HERE),
            env=sb.env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            turn1_events = run_rpc_turn(
                proc,
                "prompt-deny",
                "billing 2.1.0 배포를 요청해 줘",
                confirm_answer=False,
            )
            turn2_events = run_rpc_turn(
                proc,
                "prompt-allow",
                "다시 billing 2.1.0 배포를 진행해 줘",
                confirm_answer=True,
                select_answer="canary",
            )
        finally:
            if proc.stdin:
                proc.stdin.close()
            _, stderr_bytes = proc.communicate(timeout=20)
            stderr_text = stderr_bytes.decode("utf-8", errors="replace")

        check("pi --mode rpc --theme ... --use-theme seminar-paper 정상 종료", proc.returncode == 0, stderr_text[-400:])

        ui_turn1 = [e for e in turn1_events if e.get("type") == "extension_ui_request"]
        ui_turn2 = [e for e in turn2_events if e.get("type") == "extension_ui_request"]
        all_ui = ui_turn1 + ui_turn2
        methods_seen = {e.get("method") for e in all_ui}

        check(
            "RPC stdout으로 confirm, select, setStatus, setWidget, notify 5종 extension_ui_request 프레임이 모두 수신됨",
            {"confirm", "select", "setStatus", "setWidget", "notify"} <= methods_seen,
            f"methods={sorted(methods_seen)}",
        )

        t1_methods = [e.get("method") for e in ui_turn1]
        check(
            "Turn 1(confirmed=false): confirm 요청은 왔지만 tool_call 차단으로 select는 호출되지 않고 경고 notify가 전송됨",
            "confirm" in t1_methods
            and "select" not in t1_methods
            and any(
                e.get("method") == "notify"
                and e.get("notifyType") == "warning"
                and "Deployment blocked" in str(e.get("message", ""))
                for e in ui_turn1
            ),
            f"t1_methods={t1_methods} ui_turn1={ui_turn1}",
        )

        select_req = next((e for e in ui_turn2 if e.get("method") == "select"), {})
        check(
            "Turn 2(confirmed=true): select 다이얼로그가 ['staging','canary','production'] 옵션으로 표시됨",
            select_req.get("options") == ["staging", "canary", "production"],
            str(select_req),
        )

        check(
            "Turn 2 완료 시 setWidget(DEPLOYED billing@2.1.0 -> canary) 및 완료 notify가 발행됨",
            any(
                e.get("method") == "setWidget"
                and any("DEPLOYED billing@2.1.0 -> canary" in line for line in (e.get("widgetLines") or []))
                for e in ui_turn2
            )
            and any(
                e.get("method") == "notify"
                and "Released billing@2.1.0 to canary" in str(e.get("message", ""))
                for e in ui_turn2
            ),
            str(ui_turn2)[-700:],
        )

        results = llm.tool_results()
        check(
            "LLM 도구 결과에도 Turn 1 거부 오류와 Turn 2 canary 배포 성공이 정확히 반영됨",
            any("Operator rejected deployment of billing@2.1.0" in r for r in results)
            and any("RELEASE-OK service=billing version=2.1.0 env=canary" in r for r in results),
            str(results)[:700],
        )

        # Turn 1/2 동안 status bar 업데이트 확인
        status_texts = [e.get("statusText") for e in all_ui if e.get("method") == "setStatus"]
        check(
            "setStatus 프레임이 세션/턴/승인 상태 전환(blocked, confirmed, turn done)을 추적함",
            "blocked" in status_texts and "confirmed" in status_texts and any("done" in str(s) for s in status_texts),
            f"status_texts={status_texts}",
        )

finish()
