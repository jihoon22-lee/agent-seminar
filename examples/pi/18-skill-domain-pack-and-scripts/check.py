"""PI-18 검증: 도메인 스킬 팩(code-review/adr-writer/log-analysis/secret-scan), 번들 스크립트 결정성, --no-skills/--skill, description 비교."""
import json
import os
import pathlib
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
ANALYZE_SCRIPT = HERE / ".pi/skills/log-analysis/scripts/analyze_log.py"
SCAN_SCRIPT = HERE / ".pi/skills/secret-scan/scripts/scan_secrets.py"
SAMPLE_LOG = HERE / "sample_data/app.log"
SAMPLE_SRC = HERE / "sample_data/src"

RAW_SECRETS = [
    "FAKE_TOK_9a8b7c6d5e4f3a2b1c0d",
    "dummy-prod-pass-49281",
    "dummyDbSecret77",
    "DEMO_KEY_ci_pipeline_dummy_88421",
]


def sys_and_user(llm) -> tuple[str, str]:
    reqs = llm.main_requests()
    if not reqs:
        return "", ""
    sys_parts, user_parts = [], []
    for m in reqs[0].get("messages", []):
        role = m.get("role")
        txt = llm.message_text(m)
        if role in ("system", "developer"):
            sys_parts.append(txt)
        elif role == "user":
            user_parts.append(txt)
    return "\n".join(sys_parts), "\n".join(user_parts)


# =========================================================================
# 1. 번들 스크립트 단독 CLI 결정성 검증
# =========================================================================
p_log = subprocess.run(
    [sys.executable, str(ANALYZE_SCRIPT), str(SAMPLE_LOG), "--window", "5m", "--top", "5"],
    capture_output=True, text=True, encoding="utf-8", check=False,
)
log_json = json.loads(p_log.stdout) if p_log.returncode == 0 else {}
incidents = log_json.get("incidents", [])
check(
    "1) analyze_log.py가 10:40~10:55 ERROR 급증 구간(26건)을 결정적으로 탐지(exit 0)",
    p_log.returncode == 0
    and len(incidents) == 1
    and incidents[0]["start"] == "2026-11-03T10:40:00"
    and incidents[0]["end"] == "2026-11-03T10:55:00"
    and incidents[0]["errors"] == 26,
    f"rc={p_log.returncode} incidents={incidents}",
)

p_warn = subprocess.run(
    [
        sys.executable, str(ANALYZE_SCRIPT), str(SAMPLE_LOG),
        "--from", "2026-11-03T10:35:00", "--to", "2026-11-03T10:40:00",
        "--component", "db", "--window", "1m",
    ],
    capture_output=True, text=True, encoding="utf-8", check=False,
)
warn_json = json.loads(p_warn.stdout) if p_warn.returncode == 0 else {}
check(
    "2) analyze_log.py 드릴다운(10:35~10:40, db)이 커넥션 풀 포화 전조 WARN 6건 포착",
    p_warn.returncode == 0
    and warn_json.get("levels", {}).get("WARN") == 6
    and any("connection pool usage" in w["pattern"] for w in warn_json.get("top_warns", [])),
    str(warn_json)[:400],
)

p_scan = subprocess.run(
    [sys.executable, str(SCAN_SCRIPT), "--json", str(SAMPLE_SRC)],
    capture_output=True, text=True, encoding="utf-8", check=False,
)
scan_json = json.loads(p_scan.stdout) if p_scan.stdout.strip().startswith("{") else {}
rules = {f["rule"] for f in scan_json.get("findings", [])}
p_clean = subprocess.run(
    [sys.executable, str(SCAN_SCRIPT), "--json", str(SAMPLE_SRC / "clean_app.py")],
    capture_output=True, text=True, encoding="utf-8", check=False,
)
check(
    "3) scan_secrets.py 종료 코드 계약(오염=exit 1, 깨끗=exit 0), 4종 규칙 탐지, ignore/changeme 제외 및 마스킹",
    p_scan.returncode == 1
    and p_clean.returncode == 0
    and scan_json.get("finding_count") == 5
    and {"known-token-prefix", "hardcoded-credential", "url-credentials", "private-key-header"} <= rules
    and "changeme" not in p_scan.stdout
    and "dummy-ignored-secret" not in p_scan.stdout
    and all(sec not in p_scan.stdout for sec in RAW_SECRETS)
    and "***(" in p_scan.stdout,
    f"rc={p_scan.returncode}/{p_clean.returncode} count={scan_json.get('finding_count')} rules={rules}",
)

# =========================================================================
# 2. Pi 런타임 검증 (PiSandbox + FakeLLM)
# =========================================================================
with PiSandbox("pi-18") as sb:
    # 임시 샌드박스에서 런타임 조립 벤더 토큰(.env + ghp_/AKIA) 탐지·비유출 검증
    syn_dir = sb.root / "syn_scan"
    syn_dir.mkdir()
    syn_ghp = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
    syn_aws = "AKIA" + "0123456789ABCDEF"
    (syn_dir / ".env").write_text(f"GH_TOKEN={syn_ghp}\nAWS_KEY={syn_aws}\n", encoding="utf-8")
    # 따옴표로 감싼 JSON 키(한 줄에 두 개), 따옴표 없는 YAML 값, 중간에 -가 있는 키 형식
    syn_llm = "sk" + "-proj-" + "a1B2c3D4e5F6g7H8i9J0"
    (syn_dir / "conf.json").write_text('{"db_password": "json-dummy-4411", "api_key": "json-dummy-5522"}\n', encoding="utf-8")
    (syn_dir / "conf.yml").write_text("api_key: yaml-dummy-6633\ntoken: ${CI_TOKEN}\n", encoding="utf-8")
    (syn_dir / "client.py").write_text(f'KEY = "{syn_llm}"\ntoken = load_token()\n', encoding="utf-8")
    p_syn = subprocess.run(
        [sys.executable, str(SCAN_SCRIPT), "--json", str(syn_dir)],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    syn_findings = json.loads(p_syn.stdout).get("findings", [])
    syn_rules = {f["rule"] for f in syn_findings}
    syn_files = [pathlib.Path(f["file"]).name for f in syn_findings]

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
        "4) 런타임 조립 토큰(ghp_/AKIA/sk-proj)과 JSON·YAML 표기 탐지(exit 1), 원문 비유출, 읽지 못한 파일·폴더는 exit 2",
        p_syn.returncode == 1
        and {"env-file", "known-token-prefix"} <= syn_rules
        and syn_ghp not in p_syn.stdout
        and all(raw not in p_syn.stdout for raw in (syn_aws, syn_llm, "json-dummy", "yaml-dummy"))
        and [syn_files.count(n) for n in (".env", "conf.json", "conf.yml", "client.py")] == [3, 2, 1, 1]
        and unreadable_ok,
        f"files={syn_files} locked_rc={p_locked.returncode}\n{p_syn.stdout[:400]}",
    )

    # 5. 점진적 공개: 시스템 프롬프트에 4개 스킬 메타데이터(이름/설명/경로)만 노출, 본문 마커는 미포함
    proc_disc, _, llm_disc = sb.run_scripted(["OK"], "안녕", HERE, approve=True)
    sys_disc, _ = sys_and_user(llm_disc)
    check(
        "5) 점진적 공개: 4개 도메인 스킬 메타데이터만 시스템 프롬프트에 노출되고 본문/루브릭/템플릿 마커는 미포함",
        proc_disc.returncode == 0
        and all(name in sys_disc for name in ("code-review", "adr-writer", "log-analysis", "secret-scan"))
        and all(
            marker not in sys_disc
            for marker in (
                "[SKILL-CODE-REVIEW-PI18]",
                "[SKILL-ADR-WRITER-PI18]",
                "[SKILL-LOG-ANALYSIS-PI18]",
                "[SKILL-SECRET-SCAN-PI18]",
                "[RUBRIC-PI18]",
                "[ADR-TEMPLATE-PI18]",
            )
        ),
        sys_disc[-600:],
    )

    # 6. /skill:code-review 명시 호출 + references/rubric.md & orders.py 읽기
    proc_cr, _, llm_cr = sb.run_scripted(
        [
            ("tool", "read", {"path": str(HERE / ".pi/skills/code-review/references/rubric.md")}),
            ("tool", "read", {"path": str(HERE / "sample_data/orders.py")}),
            "REVIEW-DONE",
        ],
        "/skill:code-review sample_data/orders.py",
        HERE,
        approve=True,
    )
    _, user_cr = sys_and_user(llm_cr)
    res_cr = "\n".join(llm_cr.tool_results())
    check(
        "6) /skill:code-review 호출 시 본문+인자 확장 및 동봉 references/rubric.md·orders.py 열람 성공",
        proc_cr.returncode == 0
        and "[SKILL-CODE-REVIEW-PI18]" in user_cr
        and "sample_data/orders.py" in user_cr
        and "[RUBRIC-PI18]" in res_cr
        and "SELECT id, amount, paid FROM orders" in res_cr,
        f"user={user_cr[:200]} res={res_cr[:250]}",
    )

    # 7. /skill:adr-writer 호출 + templates/adr.md 읽기 + sb.root 임시 경로에 ADR 0002 작성
    adr_out = sb.root / "0002-sql-parameter-binding.md"
    proc_adr, _, llm_adr = sb.run_scripted(
        [
            ("tool", "read", {"path": str(HERE / ".pi/skills/adr-writer/templates/adr.md")}),
            ("tool", "read", {"path": str(HERE / "sample_data/docs/adr/0001-use-sqlite.md")}),
            (
                "tool",
                "write",
                {
                    "path": str(adr_out),
                    "content": "# ADR-0002: SQL 파라미터 바인딩 의무화\n\n## 1. 맥락\nSQL 인젝션 방지\n## 2. 결정\n플레이스홀더 바인딩 강제\n",
                },
            ),
            "ADR-DONE",
        ],
        "/skill:adr-writer SQL 파라미터 바인딩 의무화",
        HERE,
        approve=True,
    )
    _, user_adr = sys_and_user(llm_adr)
    res_adr = "\n".join(llm_adr.tool_results())
    check(
        "7) /skill:adr-writer 호출 시 templates/adr.md·기존 ADR-0001 열람 후 신규 ADR-0002 작성(저장소 무오염)",
        proc_adr.returncode == 0
        and "[SKILL-ADR-WRITER-PI18]" in user_adr
        and "[ADR-TEMPLATE-PI18]" in res_adr
        and "ADR-0001" in res_adr
        and adr_out.exists()
        and "ADR-0002" in adr_out.read_text(encoding="utf-8"),
        f"exists={adr_out.exists()} res={res_adr[:250]}",
    )

    # 8. Pi 내부 bash 도구로 번들 스크립트 2종 실제 실행 (analyze_log.py + scan_secrets.py)
    proc_run, _, llm_run = sb.run_scripted(
        [
            ("tool", "bash", {"command": f'"{sys.executable}" "{ANALYZE_SCRIPT}" sample_data/app.log --window 5m --top 5'}),
            ("tool", "bash", {"command": f'"{sys.executable}" "{SCAN_SCRIPT}" --json sample_data/src || true'}),
            "SCRIPTS-DONE",
        ],
        "/skill:log-analysis sample_data/app.log 장애 분석 후 시크릿도 점검해줘",
        HERE,
        approve=True,
    )
    _, user_run = sys_and_user(llm_run)
    res_run = "\n".join(llm_run.tool_results())
    check(
        "8) Pi bash 도구로 번들 스크립트 2종 실행: JSON 요약(errors=26, finding_count=5) 수신 및 원문 시크릿 비유출",
        proc_run.returncode == 0
        and "[SKILL-LOG-ANALYSIS-PI18]" in user_run
        and '"errors": 26' in res_run
        and '"finding_count": 5' in res_run
        and all(sec not in llm_run.all_text() for sec in RAW_SECRETS),
        res_run[:500],
    )

    # 9. --no-skills vs --no-skills --skill <path> 선택적 로드
    _, _, llm_ns = sb.run_scripted(["OK"], "no skills", HERE, approve=True, extra_args=["--no-skills"])
    sys_ns, _ = sys_and_user(llm_ns)
    _, _, llm_one = sb.run_scripted(
        ["OK"],
        "only secret-scan",
        HERE,
        approve=True,
        extra_args=["--no-skills", "--skill", str(HERE / ".pi/skills/secret-scan")],
    )
    sys_one, _ = sys_and_user(llm_one)
    check(
        "9) --no-skills는 발견 스킬 전체 비활성화, --no-skills --skill <경로>는 해당 스킬 1개만 선택 로드",
        all(n not in sys_ns for n in ("code-review", "adr-writer", "log-analysis", "secret-scan"))
        and "secret-scan" in sys_one
        and all(n not in sys_one for n in ("code-review", "adr-writer", "log-analysis")),
        f"one_has_secret={'secret-scan' in sys_one} one_has_cr={'code-review' in sys_one}",
    )

    # 10. 나쁜 description vs 좋은 description 비교 (모델이 1턴에 실제로 볼 수 있는 라우팅 단서 차이)
    _, _, llm_bad = sb.run_scripted(
        ["OK"],
        "블루문이 뭐야?",
        HERE,
        approve=True,
        extra_args=["--no-skills", "--skill", str(HERE / "compare-descriptions/bad-glossary")],
    )
    _, _, llm_good = sb.run_scripted(
        ["OK"],
        "블루문이 뭐야?",
        HERE,
        approve=True,
        extra_args=["--no-skills", "--skill", str(HERE / "compare-descriptions/good-glossary")],
    )
    sys_bad, _ = sys_and_user(llm_bad)
    sys_good, _ = sys_and_user(llm_good)
    check(
        "10) bad vs good description 비교: 둘 다 본문([GLOSSARY-BODY-PI18])은 숨기고, good만 트리거 키워드('블루문','팀 용어') 노출",
        "team-glossary" in sys_bad
        and "team-glossary" in sys_good
        and "[GLOSSARY-BODY-PI18]" not in sys_bad
        and "[GLOSSARY-BODY-PI18]" not in sys_good
        and "블루문" not in sys_bad
        and "블루문" in sys_good
        and "팀 용어" in sys_good,
        f"bad_has_kw={'블루문' in sys_bad} good_has_kw={'블루문' in sys_good}",
    )

    # 11. 음성/엣지 케이스: description 누락된 비정상 SKILL.md는 크래시 없이 무시됨
    bad_skill_dir = sb.root / "no-desc-skill"
    bad_skill_dir.mkdir()
    (bad_skill_dir / "SKILL.md").write_text("---\nname: broken-no-desc\n---\n본문만 있고 description이 없음\n", encoding="utf-8")
    proc_mal, _, llm_mal = sb.run_scripted(
        ["OK"],
        "malformed skill test",
        HERE,
        approve=True,
        extra_args=["--no-skills", "--skill", str(bad_skill_dir)],
    )
    sys_mal, _ = sys_and_user(llm_mal)
    check(
        "11) description이 빠진 비정상 SKILL.md는 프로세스 크래시 없이 자동 제외됨",
        proc_mal.returncode == 0 and "broken-no-desc" not in sys_mal,
        f"rc={proc_mal.returncode} stderr={proc_mal.stderr[:200]}",
    )

finish()
