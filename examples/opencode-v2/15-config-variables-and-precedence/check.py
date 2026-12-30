"""V2-15 검증: {env:VAR}/{file:...} 치환, root-to-cwd 탐색·우선순위, OPENCODE_CONFIG(_CONTENT), debug paths 확인."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
BILLING_DIR = HERE / "packages" / "billing"
OVERLAY_FILE = HERE / "team-overlay.jsonc"


class AuthCaptureLLM(FakeLLM):
    """요청 HTTP Authorization 헤더를 함께 기록하는 FakeLLM."""

    def __init__(self, script=None):
        super().__init__(script=script)
        self.auth_headers: list[str | None] = []

    def _send(self, handler, body, reply):
        self.auth_headers.append(handler.headers.get("Authorization"))
        super()._send(handler, body, reply)


with OpenCodeV2Sandbox(
    "v2-15",
    global_config={
        "$schema": "https://opencode.ai/config.json",
        "username": "{env:GLOBAL_ENV_USER}",
        "instructions": ["GLOBAL-INSTRUCTION"],
    },
) as sb:
    # 1. opencode debug paths (standalone=False 필수!) 전체 출력 확인
    p_paths = sb.opencode(["debug", "paths"], HERE, standalone=False)
    check(
        "1) opencode debug paths(standalone=False)가 config/data/cache/state/db 경로 출력",
        p_paths.returncode == 0
        and all(k in p_paths.stdout for k in ("config", "data", "cache", "state", "db"))
        and str(sb.opencode_dir) in p_paths.stdout,
        f"rc={p_paths.returncode}, out={p_paths.stdout[:300]}, err={p_paths.stderr[:200]}",
    )

    # 2. opencode debug paths <name> 단일 경로 조회 확인
    p_cfg_path = sb.opencode(["debug", "paths", "config"], HERE, standalone=False)
    check(
        "2) opencode debug paths config가 격리 샌드박스의 config 경로만 정확히 출력",
        p_cfg_path.returncode == 0 and pathlib.Path(p_cfg_path.stdout.strip()) == sb.opencode_dir,
        f"rc={p_cfg_path.returncode}, got={p_cfg_path.stdout.strip()!r}, want={str(sb.opencode_dir)!r}",
    )

    # 3. 음성 케이스: debug paths에 --standalone을 붙이면 오류 발생
    p_paths_bad = sb.opencode(["debug", "paths", "config"], HERE, standalone=True)
    check(
        "3) debug paths에 --standalone 전달 시 Unrecognized flag 오류로 실패(rc!=0)",
        p_paths_bad.returncode != 0 and "--standalone" in p_paths_bad.stderr,
        f"rc={p_paths_bad.returncode}, err={p_paths_bad.stderr[:220]}",
    )

    # 4. {env:VAR} 및 {file:...} 치환 + apiKey 자동 마스킹 검증
    env_full = {
        "GLOBAL_ENV_USER": "global-alice",
        "DEMO_API_BASE_URL": "http://127.0.0.1:45678/v1",
        "OPENCODE_CONFIG": str(OVERLAY_FILE),
        "OPENCODE_CONFIG_CONTENT": json.dumps({"username": "inline-content-winner"}),
    }
    sources = sb.debug_config(BILLING_DIR, extra_env=env_full)
    docs = [s for s in sources if s.get("type") == "document"]
    doc_paths = [str(d.get("path", "<OPENCODE_CONFIG_CONTENT>")) for d in docs]

    global_doc = next((d for d in docs if str(d.get("path", "")).startswith(str(sb.opencode_dir))), None)
    root_direct_doc = next((d for d in docs if d.get("path") == str(HERE / "opencode.jsonc")), None)
    demo_settings = (
        root_direct_doc.get("info", {}).get("providers", {}).get("demo", {}).get("settings", {})
        if root_direct_doc
        else {}
    )
    check(
        "4) {env:VAR}·{file:...} 치환 성공 및 debug config 내 apiKey 마스킹(***) 확인",
        global_doc is not None
        and global_doc.get("info", {}).get("username") == "global-alice"
        and root_direct_doc is not None
        and root_direct_doc.get("info", {}).get("username") == "file-operator-v2-15"
        and demo_settings.get("baseURL") == "http://127.0.0.1:45678/v1"
        and demo_settings.get("apiKey") == "***",
        f"global={global_doc}, root_direct={root_direct_doc}",
    )

    # 5. root-to-cwd 탐색 및 계층 우선순위 순서 검증
    # global < OPENCODE_CONFIG < root/opencode.jsonc < sub/opencode.jsonc
    # < root/.opencode/opencode.jsonc < sub/.opencode/opencode.jsonc < OPENCODE_CONFIG_CONTENT
    expected_markers = [
        str(sb.opencode_dir / "opencode.jsonc"),
        str(OVERLAY_FILE),
        str(HERE / "opencode.jsonc"),
        str(BILLING_DIR / "opencode.jsonc"),
        str(HERE / ".opencode" / "opencode.jsonc"),
        str(BILLING_DIR / ".opencode" / "opencode.jsonc"),
        "<OPENCODE_CONFIG_CONTENT>",
    ]
    indices = [doc_paths.index(m) if m in doc_paths else -1 for m in expected_markers]
    check(
        "5) 설정 탐색 순서: global < OPENCODE_CONFIG < 직접(root→cwd) < .opencode/(root→cwd) < CONFIG_CONTENT",
        all(i != -1 for i in indices) and indices == sorted(indices),
        f"indices={indices}, doc_paths={doc_paths}",
    )

    # 6. 권한 충돌 해소: .opencode/opencode.jsonc(allow)가 직접 opencode.jsonc(deny) 뒤에 평가됨
    agents = sb.debug_agents(HERE)
    build = next((a for a in agents if a.get("id") == "build"), None)
    matched_perms = [
        p.get("effect")
        for p in (build.get("permissions", []) if build else [])
        if p.get("action") == "shell" and p.get("resource") == "echo PRECEDENCE-CHECK"
    ]
    check(
        "6) debug agents에서 직접 opencode.jsonc(deny) 뒤에 .opencode/opencode.jsonc(allow)가 위치",
        matched_perms == ["deny", "allow"],
        f"matched_perms={matched_perms}",
    )

    # 7. 실제 실행 검증: .opencode/opencode.jsonc(allow) 승리 -> OPENCODE_CONFIG_CONTENT(deny)로 재역전
    proc_allow, evs_allow, _ = sb.run_scripted(
        [("tool", "shell", {"command": "echo PRECEDENCE-CHECK", "description": "precedence allow"}), "ALLOW-DONE"],
        "run check",
        HERE,
    )
    allow_ok = any(
        e.get("type") == "tool_use"
        and "PRECEDENCE-CHECK" in str(e.get("part", {}).get("state", {}).get("output", ""))
        for e in evs_allow
    )
    proc_deny, evs_deny, _ = sb.run_scripted(
        [("tool", "shell", {"command": "echo PRECEDENCE-CHECK", "description": "precedence deny"}), "DENY-DONE"],
        "run check",
        HERE,
        extra_env={
            "OPENCODE_CONFIG_CONTENT": json.dumps(
                {"permissions": [{"action": "shell", "resource": "echo PRECEDENCE-CHECK", "effect": "deny"}]}
            )
        },
    )
    deny_blocked = any(
        e.get("type") == "tool_use"
        and e.get("part", {}).get("state", {}).get("status") == "error"
        for e in evs_deny
    )
    check(
        "7) 런타임 우선순위: .opencode/(allow)가 직접 설정(deny)을 이기고, CONFIG_CONTENT(deny)가 최우선으로 재차단",
        proc_allow.returncode == 0 and allow_ok and proc_deny.returncode == 0 and deny_blocked,
        f"allow=({proc_allow.returncode}, {allow_ok}), deny=({proc_deny.returncode}, {deny_blocked})",
    )

    # 8. {file:...} apiKey 실제 전송 검증 (debug config는 마스킹하지만 HTTP Authorization 헤더에는 원문 전달)
    secret_work = sb.root / "secret-delivery"
    secret_work.mkdir()
    (secret_work / "key.txt").write_text("demo-file-key-v2-15\n", encoding="utf-8")
    with AuthCaptureLLM(script=["SECRET-DELIVERED"]) as llm:
        (secret_work / "opencode.jsonc").write_text(
            json.dumps(
                {
                    "provider": {
                        "fake": {
                            "npm": "@ai-sdk/openai-compatible",
                            "name": "fake",
                            "options": {"baseURL": "{env:FAKE_LLM_URL}", "apiKey": "{file:./key.txt}"},
                            "models": {
                                "echo": {"name": "echo", "tool_call": True, "limit": {"context": 128000, "output": 8192}}
                            },
                        }
                    }
                }
            ),
            encoding="utf-8",
        )
        p_sec = sb.opencode(
            ["run", "-m", "fake/echo", "--format", "json", "--archived", "--auto", "ping"],
            secret_work,
            extra_env={"FAKE_LLM_URL": llm.base_url},
        )
        check(
            "8) {file:./key.txt}로 주입한 apiKey가 실제 HTTP 요청 Authorization 헤더에 원문 전달됨",
            p_sec.returncode == 0 and "Bearer demo-file-key-v2-15" in llm.auth_headers,
            f"rc={p_sec.returncode}, headers={llm.auth_headers}, err={p_sec.stderr[:200]}",
        )

    # 9. 음성/경계 케이스: 미설정 {env:...} 및 존재하지 않는 {file:...}는 크래시 없이 빈 문자열로 처리
    edge_dir = sb.root / "missing-vars"
    edge_dir.mkdir()
    (edge_dir / "opencode.jsonc").write_text(
        json.dumps({"username": "{env:UNSET_VAR_V2_15}|{file:./no-such-file.txt}"}),
        encoding="utf-8",
    )
    edge_sources = sb.debug_config(edge_dir)
    edge_doc = next((s for s in edge_sources if s.get("path") == str(edge_dir / "opencode.jsonc")), None)
    check(
        "9) 미설정 {env:...}·존재하지 않는 {file:...}는 오류 종료 없이 빈 문자열('')로 치환",
        edge_doc is not None and edge_doc.get("info", {}).get("username") == "|",
        f"edge_doc={edge_doc}",
    )

finish()
