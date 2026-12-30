"""V2-20 검증: 스크립트 번들 스킬(log-analysis, secret-scan)의 점진적 공개·로드·결정적 실행 및 시크릿 마스킹 확인."""
import json
import os
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
SUMMARIZE_SCRIPT = HERE / ".opencode/skills/log-analysis/scripts/summarize_log.py"
SCAN_SCRIPT = HERE / ".opencode/skills/secret-scan/scripts/scan_secrets.py"
SAMPLE_LOG = HERE / "sample_data/app.log"
SAMPLE_SRC = HERE / "sample_data/src"

# Raw fake secrets that MUST NEVER leak unmasked in scanner output
RAW_SECRETS = [
    "FAKE_TOK_9a8b7c6d5e4f3a2b1c0d",
    "dummy-prod-pass-49281",
    "dummyDbSecret77",
    "DEMO_KEY_ci_pipeline_dummy_88421",
]

# 1. Direct CLI determinism check: summarize_log.py
p_log = subprocess.run(
    [sys.executable, str(SUMMARIZE_SCRIPT), str(SAMPLE_LOG), "--window", "5m", "--top", "10"],
    capture_output=True, text=True, encoding="utf-8", check=False,
)
check("summarize_log.py 직접 실행이 exit 0으로 유효 JSON 반환", p_log.returncode == 0, p_log.stderr[:300])
log_summary = json.loads(p_log.stdout) if p_log.returncode == 0 else {}
incidents = log_summary.get("incidents", [])
check(
    "summarize_log.py가 10:40~10:55 에러 급증 구간(ERROR 44건: payment 32 + db 12)을 결정적으로 탐지",
    len(incidents) == 1
    and incidents[0]["start"] == "2026-11-03T10:40:00"
    and incidents[0]["end"] == "2026-11-03T10:55:00"
    and incidents[0]["errors"] == 44,
    str(incidents),
)

p_warn = subprocess.run(
    [
        sys.executable, str(SUMMARIZE_SCRIPT), str(SAMPLE_LOG),
        "--from", "2026-11-03T10:35:00", "--to", "2026-11-03T10:40:00",
        "--component", "db", "--window", "1m", "--sample", "10",
    ],
    capture_output=True, text=True, encoding="utf-8", check=False,
)
warn_summary = json.loads(p_warn.stdout) if p_warn.returncode == 0 else {}
check(
    "급증 직전(10:35~10:40) db 필터 실행 시 커넥션 풀 포화 전조 WARN 8건 탐지",
    warn_summary.get("levels", {}).get("WARN") == 8
    and any("connection pool usage" in w["pattern"] for w in warn_summary.get("top_warns", [])),
    str(warn_summary),
)

# 2. Direct CLI determinism check: scan_secrets.py (dirty directory vs clean file + runtime-assembled real prefixes)
p_scan = subprocess.run(
    [sys.executable, str(SCAN_SCRIPT), "--json", str(SAMPLE_SRC)],
    capture_output=True, text=True, encoding="utf-8", check=False,
)
scan_json = json.loads(p_scan.stdout) if p_scan.stdout.strip().startswith("{") else {}
found_rules = {f["rule"] for f in scan_json.get("findings", [])}
check(
    "scan_secrets.py가 오염 디렉터리에서 exit 1과 5개 규칙(토큰·비밀번호·URL·개인키·고엔트로피)을 탐지",
    p_scan.returncode == 1
    and {"known-token-prefix", "hardcoded-credential", "url-credentials", "private-key-header", "high-entropy-string"} <= found_rules,
    f"rc={p_scan.returncode} rules={found_rules}",
)
check(
    "스캐너가 플레이스홀더(changeme)와 '# secret-scan: ignore' 줄을 제외하고 원문 비밀값을 마스킹함",
    "changeme" not in p_scan.stdout
    and "LEGACY_API_KEY" not in p_scan.stdout
    and all(sec not in p_scan.stdout for sec in RAW_SECRETS)
    and "***(" in p_scan.stdout,
    p_scan.stdout[:500],
)

p_clean = subprocess.run(
    [sys.executable, str(SCAN_SCRIPT), "--json", str(SAMPLE_SRC / "app.py")],
    capture_output=True, text=True, encoding="utf-8", check=False,
)
check(
    "환경 변수만 사용하는 깨끗한 app.py 스캔 시 exit 0 및 탐지 0건",
    p_clean.returncode == 0 and json.loads(p_clean.stdout).get("finding_count") == 0,
    p_clean.stdout[:300],
)

# 3. Real opencode v2.6.7 end-to-end scripted workflow: load both skills -> run bundled scripts via shell
with OpenCodeV2Sandbox("v2-20") as sb:
    # Also verify runtime-assembled vendor-style token (.env + synthetic ghp_/AKIA) inside temp sandbox
    tmp_dirty = sb.root / "extra_scan"
    tmp_dirty.mkdir()
    syn_ghp = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
    syn_aws = "AKIA" + "0123456789ABCDEF"
    (tmp_dirty / ".env").write_text(f"GH_TOKEN={syn_ghp}\nAWS_KEY={syn_aws}\n", encoding="utf-8")
    # 따옴표로 감싼 JSON 키(한 줄에 두 개, 규칙이 모르는 pwd 값도 같은 줄에), 따옴표 없는 YAML 값, 중간에 -가 있는 키 형식
    syn_llm = "sk" + "-proj-" + "a1B2c3D4e5F6g7H8i9J0"
    (tmp_dirty / "conf.json").write_text('{"db_password": "json-dummy-4411", "api_key": "json-dummy-5522", "pwd": "undetected-dummy"}\n', encoding="utf-8")
    # 키 자리에 온 토큰도 원문으로 출력되면 안 된다.
    key_token, val_token = "Zx9aB3cD5eF7gH9i" + "J1kL3mN5oP7qR9sT", "Qw8eR6tY4uI2oP0a" + "S9dF7gH5jK3lZ1xC"
    (tmp_dirty / "map.json").write_text(f'{{"{key_token}": "{val_token}"}}\n', encoding="utf-8")
    (tmp_dirty / "conf.yml").write_text("api_key: yaml-dummy-6633\ntoken: ${CI_TOKEN}\n", encoding="utf-8")
    (tmp_dirty / "client.py").write_text(f'KEY = "{syn_llm}"\ntoken = load_token()\n', encoding="utf-8")
    # URL의 사용자 이름도 토큰일 수 있으므로 키 이름처럼 출력되면 안 된다.
    (tmp_dirty / "urls.txt").write_text(f"https://corp-user-dummy:url-dummy-8899@db.example/x\nhttps://bot-user-dummy:{syn_ghp}@git.example/x\n", encoding="utf-8")
    p_env = subprocess.run(
        [sys.executable, str(SCAN_SCRIPT), "--json", str(tmp_dirty)],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    env_findings = json.loads(p_env.stdout).get("findings", [])
    env_rules = {f["rule"] for f in env_findings}
    env_files = [f["file"] for f in env_findings]

    # 읽지 못한 파일이나 폴더가 있으면 "깨끗함(0)"이 아니라 2로 끝나야 한다. (root는 권한과 무관하게 읽으므로 제외)
    locked = sb.root / "locked"
    (locked / "dir").mkdir(parents=True)
    (locked / "secret.py").write_text('PASSWORD = "locked-dummy-7744"\n', encoding="utf-8")
    (locked / "secret.py").chmod(0)
    (locked / "dir").chmod(0)
    p_locked = subprocess.run(
        [sys.executable, str(SCAN_SCRIPT), "--json", str(locked)],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    unreadable_ok = os.access(locked / "secret.py", os.R_OK) or (
        p_locked.returncode == 2 and {e["file"] for e in json.loads(p_locked.stdout)["errors"]} == {"secret.py", "dir"}
    )
    (locked / "secret.py").chmod(0o600)
    (locked / "dir").chmod(0o700)
    check(
        "런타임 조립 토큰(ghp_/AKIA/sk-proj)과 JSON·YAML 표기도 원문 유출 없이 탐지, 읽지 못한 파일·폴더는 exit 2",
        p_env.returncode == 1
        and "env-file" in env_rules
        and "known-token-prefix" in env_rules
        and syn_ghp not in p_env.stdout
        and all(raw not in p_env.stdout for raw in (syn_aws, syn_llm, key_token, val_token, "json-dummy", "yaml-dummy", "undetected-dummy", "url-dummy", "user-dummy"))
        and [env_files.count(n) for n in (".env", "conf.json", "conf.yml", "client.py", "urls.txt", "map.json")] == [3, 2, 1, 1, 2, 2]
        and unreadable_ok,
        f"files={env_files} locked_rc={p_locked.returncode}\n{p_env.stdout[:400]}",
    )

    log_cmd = f"python3 {SUMMARIZE_SCRIPT} sample_data/app.log --window 5m --top 5"
    scan_cmd = f"python3 {SCAN_SCRIPT} --json sample_data/src || true"
    proc, events, llm = sb.run_scripted(
        [
            ("tool", "skill", {"id": "log-analysis"}),
            ("tool", "shell", {"command": log_cmd, "description": "summarize app.log"}),
            ("tool", "skill", {"id": "secret-scan"}),
            ("tool", "shell", {"command": scan_cmd, "description": "scan secrets in sample_data/src"}),
            "ANALYSIS-COMPLETE",
        ],
        "log-analysis로 sample_data/app.log를 분석하고 secret-scan으로 sample_data/src를 점검해줘.",
        HERE,
    )
    check("opencode v2 run 정상 종료", proc.returncode == 0, proc.stderr[-400:])

    reqs = llm.main_requests()
    req0_str = json.dumps(reqs[0], ensure_ascii=False) if reqs else ""
    check(
        "점진적 공개: 초기 요청에 두 스킬 메타데이터만 포함되고 본문 마커는 노출되지 않음",
        "<id>log-analysis</id>" in req0_str
        and "<id>secret-scan</id>" in req0_str
        and "[LOG-ANALYSIS-SKILL-V2]" not in req0_str
        and "[SECRET-SCAN-SKILL-V2]" not in req0_str,
        req0_str[:400],
    )

    results = llm.tool_results()
    check(
        "skill({id: 'log-analysis'})와 skill({id: 'secret-scan'}) 호출로 두 본문과 Base directory 전달됨",
        any("[LOG-ANALYSIS-SKILL-V2]" in r and "Base directory for this skill:" in r for r in results)
        and any("[SECRET-SCAN-SKILL-V2]" in r and "Base directory for this skill:" in r for r in results),
        str([r[:180] for r in results])[:500],
    )
    check(
        "shell로 번들 스크립트 2종 실행 후 구조화 JSON 요약 수신 및 원문 시크릿 비유출 확인",
        any('"incidents"' in r and '"errors": 44' in r for r in results)
        and any('"finding_count": 6' in r and '"hardcoded-credential"' in r and '"known-token-prefix"' in r for r in results)
        and all(sec not in "\n".join(results) for sec in RAW_SECRETS),
        str([r[:200] for r in results])[:600],
    )

finish()
