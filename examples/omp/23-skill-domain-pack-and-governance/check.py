"""OMP-23 검증: 도메인 스킬 팩(code-review/adr-writer/log-analysis/secret-scan), 결정적 번들 스크립트, OMP 스킬 거버넌스(ignoredSkills/includeSkills/manualSkills/customDirectories/--skills/--no-skills/--skill), bad vs good description 비교."""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
ANALYZE_SCRIPT = HERE / ".omp/skills/log-analysis/scripts/analyze_log.py"
SCAN_SCRIPT = HERE / ".agents/skills/secret-scan/scripts/scan_secrets.py"
SAMPLE_LOG = HERE / "sample_data/app.log"
SAMPLE_SRC = HERE / "sample_data/src"
EXTRA_SKILLS_DIR = HERE / "extra-team-skills"

RAW_SECRETS = [
    "FAKE_TOK_9a8b7c6d5e4f3a2b1c0d",
    "dummy-prod-pass-49281",
    "dummyDbSecret77",
    "DEMO_KEY_ci_pipeline_dummy_88421",
]
ALL_FOUR = ("code-review", "adr-writer", "log-analysis", "secret-scan")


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
# 1~2. 번들 Python 스크립트 결정성 및 종료 코드 계약(0/1/2)
# =========================================================================
p_log = subprocess.run(
    [sys.executable, str(ANALYZE_SCRIPT), str(SAMPLE_LOG), "--window", "5m", "--top", "5"],
    capture_output=True, text=True, encoding="utf-8", check=False,
)
log_json = json.loads(p_log.stdout) if p_log.returncode == 0 else {}
incidents = log_json.get("incidents", [])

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
    "1) analyze_log.py 결정성: 5m 창 ERROR 급증(10:40~10:55, 24건) + 직전 1m db WARN 전조(6건) 포착",
    p_log.returncode == 0
    and len(incidents) == 1
    and incidents[0]["start"] == "2026-11-03T10:40:00"
    and incidents[0]["end"] == "2026-11-03T10:55:00"
    and incidents[0]["errors"] == 24
    and p_warn.returncode == 0
    and warn_json.get("levels", {}).get("WARN") == 6
    and any("connection pool usage" in w["pattern"] for w in warn_json.get("top_warns", [])),
    f"incidents={incidents} warn={warn_json.get('levels')}",
)

p_scan = subprocess.run(
    [sys.executable, str(SCAN_SCRIPT), "--json", str(SAMPLE_SRC)],
    capture_output=True, text=True, encoding="utf-8", check=False,
)
scan_json = json.loads(p_scan.stdout) if p_scan.stdout.strip().startswith("{") else {}
scan_rules = {f["rule"] for f in scan_json.get("findings", [])}
p_clean = subprocess.run(
    [sys.executable, str(SCAN_SCRIPT), "--json", str(SAMPLE_SRC / "clean_app.py")],
    capture_output=True, text=True, encoding="utf-8", check=False,
)
p_missing = subprocess.run(
    [sys.executable, str(SCAN_SCRIPT), "--json", str(SAMPLE_SRC / "does_not_exist.py")],
    capture_output=True, text=True, encoding="utf-8", check=False,
)
check(
    "2) scan_secrets.py 종료 코드 계약(깨끗=0 / 탐지=1 / 오류=2), 4종 규칙 탐지, ignore·changeme 제외 및 마스킹",
    p_clean.returncode == 0
    and p_scan.returncode == 1
    and p_missing.returncode == 2
    and scan_json.get("finding_count") == 5
    and {"known-token-prefix", "hardcoded-credential", "url-credentials", "private-key-header"} <= scan_rules
    and "changeme" not in p_scan.stdout
    and "dummy-ignored-secret" not in p_scan.stdout
    and all(sec not in p_scan.stdout for sec in RAW_SECRETS)
    and "***(" in p_scan.stdout,
    f"rc={p_clean.returncode}/{p_scan.returncode}/{p_missing.returncode} count={scan_json.get('finding_count')} rules={scan_rules}",
)

# =========================================================================
# 3~11. OMP 격리 샌드박스(OmpSandbox + FakeLLM) 검증
# =========================================================================
with OmpSandbox("omp-23") as sb:
    # 3. Push-protection-safe: 런타임 조립 벤더 토큰(.env + ghp_/AKIA/PEM)을 sb.root에서만 생성·검증
    syn_dir = sb.root / "syn_secrets"
    syn_dir.mkdir()
    syn_ghp = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
    syn_aws = "AK" + "IA" + "0123456789ABCDEF"
    syn_pem = "-----BEGIN " + "PRIVATE KEY-----"
    (syn_dir / ".env").write_text(f"GH_TOKEN={syn_ghp}\nAWS_KEY={syn_aws}\n", encoding="utf-8")
    (syn_dir / "key.pem").write_text(f"{syn_pem}\nFAKEBODY\n", encoding="utf-8")
    # 따옴표로 감싼 JSON 키, 따옴표 없는 YAML 값, 중간에 -가 있는 키 형식
    syn_llm = "sk" + "-proj-" + "a1B2c3D4e5F6g7H8i9J0"
    (syn_dir / "conf.json").write_text('{"db_password": "json-dummy-4411"}\n', encoding="utf-8")
    (syn_dir / "conf.yml").write_text("api_key: yaml-dummy-5522\ntoken: ${CI_TOKEN}\n", encoding="utf-8")
    (syn_dir / "client.py").write_text(f'KEY = "{syn_llm}"\n', encoding="utf-8")
    p_syn = subprocess.run(
        [sys.executable, str(SCAN_SCRIPT), "--json", str(syn_dir)],
        capture_output=True, text=True, encoding="utf-8", check=False,
    )
    syn_findings = json.loads(p_syn.stdout).get("findings", [])
    syn_rules = {f["rule"] for f in syn_findings}
    syn_files = [f["file"] for f in syn_findings]

    # 읽지 못한 파일이나 폴더가 있으면 "깨끗함(0)"이 아니라 2로 끝나야 한다. (root는 권한과 무관하게 읽으므로 제외)
    locked = sb.root / "locked"
    (locked / "dir").mkdir(parents=True)
    (locked / "secret.py").write_text('PASSWORD = "locked-dummy-6633"\n', encoding="utf-8")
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
        "3) sb.root 런타임 조립 토큰(ghp_/AKIA/PEM/sk-proj)과 JSON·YAML 표기 탐지(exit 1), 원문 비유출, 읽지 못한 파일·폴더는 exit 2",
        p_syn.returncode == 1
        and {"env-file", "known-token-prefix", "private-key-header"} <= syn_rules
        and syn_ghp not in p_syn.stdout
        and syn_aws not in p_syn.stdout
        and syn_pem not in p_syn.stdout
        and all(syn_files.count(name) == 1 for name in ("conf.json", "conf.yml", "client.py"))
        and unreadable_ok,
        f"files={syn_files} locked_rc={p_locked.returncode}\n{p_syn.stdout[:400]}",
    )

    # 4. 점진적 공개 + 이중 경로(.omp/skills + .agents/skills) 탐지
    rs_all = sb.render_system(HERE, ["-p"])
    check(
        "4) 점진적 공개: .omp/skills(3개) + .agents/skills(secret-scan) 메타데이터만 노출, 본문·루브릭·템플릿 마커는 비노출",
        all(name in rs_all for name in ALL_FOUR)
        and all(
            marker not in rs_all
            for marker in (
                "[SKILL-CODE-REVIEW-OMP23]",
                "[SKILL-ADR-WRITER-OMP23]",
                "[SKILL-LOG-ANALYSIS-OMP23]",
                "[SKILL-SECRET-SCAN-OMP23]",
                "[RUBRIC-OMP23]",
                "[ADR-TEMPLATE-OMP23]",
            )
        ),
        rs_all[-600:],
    )

    # 5. /skill:code-review & /skill:adr-writer & 번들 스크립트 실시간 실행 (FakeLLM)
    adr_out = sb.root / "0002-sql-parameter-binding.md"
    proc_run, _, llm_run = sb.run_scripted(
        [
            ("tool", "read", {"path": str(HERE / ".omp/skills/code-review/references/rubric.md")}),
            ("tool", "read", {"path": str(HERE / ".omp/skills/adr-writer/templates/adr.md")}),
            ("tool", "bash", {"command": f'"{sys.executable}" "{ANALYZE_SCRIPT}" sample_data/app.log --window 5m --top 5'}),
            ("tool", "bash", {"command": f'"{sys.executable}" "{SCAN_SCRIPT}" --json sample_data/src || true'}),
            (
                "tool",
                "write",
                {
                    "path": str(adr_out),
                    "content": "# ADR-0002: SQL 파라미터 바인딩 강제\n\n## 1. 맥락\n인젝션 방지\n",
                },
            ),
            "DOMAIN-PACK-DONE",
        ],
        "/skill:code-review sample_data/orders.py",
        HERE,
    )
    _, usr_run = sys_and_user(llm_run)
    res_run = "\n".join(llm_run.tool_results())
    check(
        "5) 런타임 스킬 확장 + 동봉 rubric/template 열람 + 번들 스크립트 2종 실행 + sb.root ADR-0002 작성(시크릿 원문 비유출)",
        proc_run.returncode == 0
        and "[SKILL-CODE-REVIEW-OMP23]" in usr_run
        and "[RUBRIC-OMP23]" in res_run
        and "[ADR-TEMPLATE-OMP23]" in res_run
        and '"errors": 24' in res_run
        and '"finding_count": 5' in res_run
        and adr_out.exists()
        and all(sec not in llm_run.all_text() for sec in RAW_SECRETS),
        f"rc={proc_run.returncode} exists={adr_out.exists()} res={res_run[:400]}",
    )

    # 6. 거버넌스 1: skills.ignoredSkills
    sb.write_config("skills:\n  ignoredSkills:\n    - adr-writer\n")
    rs_ign = sb.render_system(HERE, ["-p"])
    check(
        "6) skills.ignoredSkills=[adr-writer]: adr-writer만 제외되고 나머지 3개 스킬 유지",
        "adr-writer" not in rs_ign
        and all(n in rs_ign for n in ("code-review", "log-analysis", "secret-scan")),
        f"has={[n for n in ALL_FOUR if n in rs_ign]}",
    )

    # 7. 거버넌스 2: skills.includeSkills
    sb.write_config("skills:\n  includeSkills:\n    - code-*\n    - log-*\n")
    rs_inc = sb.render_system(HERE, ["-p"])
    check(
        "7) skills.includeSkills=[code-*, log-*]: 허용 글롭에 일치하는 2개만 노출되고 adr-writer·secret-scan 제외",
        "code-review" in rs_inc
        and "log-analysis" in rs_inc
        and "adr-writer" not in rs_inc
        and "secret-scan" not in rs_inc,
        f"has={[n for n in ALL_FOUR if n in rs_inc]}",
    )

    # 8. 거버넌스 3: skills.manualSkills — 자동 광고에서는 숨기되 /skill:code-review 명시 호출은 허용!
    sb.write_config("skills:\n  manualSkills:\n    - code-review\n")
    rs_man = sb.render_system(HERE, ["-p"])
    proc_man, _, llm_man = sb.run_scripted(["MANUAL-OK"], "/skill:code-review sample_data/orders.py", HERE)
    sys_man, usr_man = sys_and_user(llm_man)
    check(
        "8) skills.manualSkills=[code-review]: 시스템 프롬프트 자동 광고에서는 숨겨지지만 /skill:code-review 명시 호출 시 본문 정상 확장",
        proc_man.returncode == 0
        and "code-review" not in rs_man
        and "code-review" not in sys_man
        and "adr-writer" in sys_man
        and "[SKILL-CODE-REVIEW-OMP23]" in usr_man,
        f"rs_has={'code-review' in rs_man} sys_has={'code-review' in sys_man} usr_has={'[SKILL-CODE-REVIEW-OMP23]' in usr_man}",
    )

    # 9. 거버넌스 4: skills.customDirectories — 외부 팀 공용 스킬 디렉터리 추가 탐지
    sb.write_config(f"skills:\n  customDirectories:\n    - {json.dumps(str(EXTRA_SKILLS_DIR))}\n")
    rs_cust = sb.render_system(HERE, ["-p"])
    check(
        "9) skills.customDirectories: 외부 extra-team-skills의 incident-triage가 기존 4개 스킬과 함께 탐지됨",
        "incident-triage" in rs_cust and all(n in rs_cust for n in ALL_FOUR),
        f"incident={'incident-triage' in rs_cust}",
    )

    # 10. 거버넌스 5: CLI 플래그 --skills <glob>, --no-skills, --no-skills --skill <path>
    sb.write_config("{}\n")
    _, _, llm_glob = sb.run_scripted(["OK"], "hi", HERE, extra_args=["--skills", "log-*,secret-*"])
    sys_glob, _ = sys_and_user(llm_glob)

    _, _, llm_none = sb.run_scripted(["OK"], "hi", HERE, extra_args=["--no-skills"])
    sys_none, _ = sys_and_user(llm_none)

    _, _, llm_one = sb.run_scripted(
        ["OK"],
        "hi",
        HERE,
        extra_args=["--no-skills", "--skill", str(HERE / ".agents/skills/secret-scan")],
    )
    sys_one, _ = sys_and_user(llm_one)
    check(
        "10) CLI 플래그 제어: --skills(2개 필터), --no-skills(전부 차단), --no-skills --skill <path>(secret-scan 1개 정밀 주입)",
        ("log-analysis" in sys_glob and "secret-scan" in sys_glob and "code-review" not in sys_glob and "adr-writer" not in sys_glob)
        and all(n not in sys_none for n in ALL_FOUR)
        and ("secret-scan" in sys_one and all(n not in sys_one for n in ("code-review", "adr-writer", "log-analysis"))),
        f"glob={[n for n in ALL_FOUR if n in sys_glob]} none={[n for n in ALL_FOUR if n in sys_none]} one={[n for n in ALL_FOUR if n in sys_one]}",
    )

    # 11. 나쁜 description vs 좋은 description 비교 (1턴 모델 시야의 라우팅 키워드 차이)
    _, _, llm_bad = sb.run_scripted(
        ["OK"],
        "블루문이 뭐야?",
        HERE,
        extra_args=["--no-skills", "--skill", str(HERE / "compare-descriptions/bad-glossary")],
    )
    _, _, llm_good = sb.run_scripted(
        ["OK"],
        "블루문이 뭐야?",
        HERE,
        extra_args=["--no-skills", "--skill", str(HERE / "compare-descriptions/good-glossary")],
    )
    sys_bad, _ = sys_and_user(llm_bad)
    sys_good, _ = sys_and_user(llm_good)
    check(
        "11) bad vs good description 비교: 둘 다 본문([GLOSSARY-BODY-OMP23])은 숨기고, good만 트리거 키워드('블루문','팀 용어') 노출",
        "team-glossary" in sys_bad
        and "team-glossary" in sys_good
        and "[GLOSSARY-BODY-OMP23]" not in sys_bad
        and "[GLOSSARY-BODY-OMP23]" not in sys_good
        and "블루문" not in sys_bad
        and "블루문" in sys_good
        and "팀 용어" in sys_good,
        f"bad_kw={'블루문' in sys_bad} good_kw={'블루문' in sys_good}",
    )

finish()
