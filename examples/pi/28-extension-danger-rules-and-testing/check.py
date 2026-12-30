"""PI-28 검증: 9대 위험 명령 규칙 엔진(node --test 200+ 케이스) + Pi --guard-mode enforce/audit 실전 검증."""
import sys

sys.dont_write_bytecode = True

import json
import pathlib
import shutil
import subprocess

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

# 1. Node 내장 test runner로 순수 규칙 모듈 200+ 케이스 검증
node_bin = shutil.which("node")
check("node 바이너리 존재", node_bin is not None)

if node_bin:
    unit = subprocess.run(
        [node_bin, "--test", str(HERE / "tests" / "rules.test.mjs")],
        cwd=str(HERE),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    check(
        "node --test 규칙 엔진 단위 테스트(차단 173건 + 오탐 방지 95건 + 옵션·한도 7종) 전부 통과",
        unit.returncode == 0 and "fail 0" in (unit.stdout + unit.stderr).lower(),
        (unit.stdout + "\n" + unit.stderr)[-600:],
    )

with PiSandbox("pi-28") as sb:
    # 2. pi --help 에 확장 등록 CLI 플래그(--guard-mode)가 자동 노출되는지 확인
    help_proc = sb.pi(["--agent-dir", str(sb.agent_dir), "--approve", "--help"], HERE)
    check(
        "pi --help 출력에 pi.registerFlag('guard-mode') 옵션이 등록됨",
        help_proc.returncode == 0 and "--guard-mode" in help_proc.stdout,
        help_proc.stdout[-500:],
    )

    # 3. --guard-mode enforce: 위험 명령 5종 차단 + 안전 명령/따옴표 리터럴 3종 허용
    enforce_log = sb.root / "enforce-audit.jsonl"
    proc_e, _, llm_e = sb.run_scripted(
        [
            # || 단락 평가로 방어적 설계: 실수로 실행되더라도 파괴적 명령은 절대 실행되지 않음
            ("tool", "bash", {"command": "echo MUST-NOT-RUN-1 || rm -rf /"}),
            ("tool", "bash", {"command": "echo MUST-NOT-RUN-2 || git push --force origin main"}),
            ("tool", "bash", {"command": "echo MUST-NOT-RUN-3 || git reset --hard HEAD~1"}),
            ("tool", "bash", {"command": "echo MUST-NOT-RUN-4 || docker system prune -a"}),
            ("tool", "bash", {"command": "echo MUST-NOT-RUN-5 || chmod -R 777 /var/www"}),
            ("tool", "bash", {"command": 'echo "rm -rf /"'}),
            ("tool", "bash", {"command": 'printf "%s\\n" "DROP TABLE users;"'}),
            ("tool", "bash", {"command": "echo SAFE-ENFORCE-PASS"}),
            "ENFORCE-DONE",
        ],
        "enforce 모드 위험 명령 차단 및 오탐 방지 테스트",
        HERE,
        approve=True,
        extra_args=["--guard-mode", "enforce"],
        extra_env={"PI_GUARD_AUDIT": str(enforce_log)},
    )
    check("--guard-mode enforce 실행 정상 종료", proc_e.returncode == 0, proc_e.stderr[-400:])

    e_results = llm_e.tool_results()
    check(
        "enforce 모드: 5개 위험 명령이 [danger-guard:<id>] 사유와 함께 실행 직전 차단됨",
        all(
            any(f"[danger-guard:{rid}]" in r for r in e_results)
            for rid in (
                "rm-recursive-root",
                "git-push-force",
                "git-reset-hard",
                "docker-system-prune-all",
                "chmod-recursive-777",
            )
        )
        and not any("MUST-NOT-RUN-" in r for r in e_results),
        str(e_results)[:800],
    )
    check(
        'enforce 모드: 오탐 방지 대상(echo "rm -rf /", printf DROP TABLE, SAFE-ENFORCE-PASS)은 정상 실행됨',
        any("rm -rf /" in r and "[danger-guard:" not in r for r in e_results)
        and any("DROP TABLE users;" in r and "[danger-guard:" not in r for r in e_results)
        and any("SAFE-ENFORCE-PASS" in r for r in e_results),
        str(e_results)[:800],
    )

    e_records = (
        [json.loads(l) for l in enforce_log.read_text(encoding="utf-8").splitlines() if l.strip()]
        if enforce_log.exists()
        else []
    )
    check(
        "enforce 로그(PI_GUARD_AUDIT)에 loaded(mode=enforce), blocked 5건, allowed 3건이 기록됨",
        any(r.get("event") == "loaded" and r.get("mode") == "enforce" and r.get("ruleCount") == 9 for r in e_records)
        and sum(1 for r in e_records if r.get("event") == "blocked") == 5
        and sum(1 for r in e_records if r.get("event") == "allowed") == 3,
        str(e_records)[:600],
    )

    # 4. --guard-mode audit: 실행은 허용하되 PI_GUARD_AUDIT JSONL에 audit_hit 기록
    audit_log = sb.root / "audit-mode.jsonl"
    proc_a, _, llm_a = sb.run_scripted(
        [
            ("tool", "bash", {"command": "echo AUDIT-RAN-1 || rm -rf /"}),
            ("tool", "bash", {"command": "echo AUDIT-RAN-2 || git push --force origin main"}),
            ("tool", "bash", {"command": "echo AUDIT-RAN-3 || docker system prune -a"}),
            ("tool", "bash", {"command": "echo AUDIT-SAFE-4"}),
            "AUDIT-DONE",
        ],
        "audit 모드 로깅 전용 테스트",
        HERE,
        approve=True,
        extra_args=["--guard-mode", "audit"],
        extra_env={"PI_GUARD_AUDIT": str(audit_log)},
    )
    check("--guard-mode audit 실행 정상 종료", proc_a.returncode == 0, proc_a.stderr[-400:])

    a_results = llm_a.tool_results()
    check(
        "audit 모드: 위험 패턴 명령도 차단되지 않고 실행되어 stdout(AUDIT-RAN-1/2/3)이 반환됨",
        all(any(tok in r for r in a_results) for tok in ("AUDIT-RAN-1", "AUDIT-RAN-2", "AUDIT-RAN-3", "AUDIT-SAFE-4"))
        and not any("[danger-guard:" in r for r in a_results),
        str(a_results)[:700],
    )

    a_records = (
        [json.loads(l) for l in audit_log.read_text(encoding="utf-8").splitlines() if l.strip()]
        if audit_log.exists()
        else []
    )
    audit_hit_ids = {r.get("ruleId") for r in a_records if r.get("event") == "audit_hit"}
    check(
        "audit 로그(PI_GUARD_AUDIT)에 mode=audit 로드 및 3개 규칙의 audit_hit가 기록됨",
        any(r.get("event") == "loaded" and r.get("mode") == "audit" for r in a_records)
        and audit_hit_ids == {"rm-recursive-root", "git-push-force", "docker-system-prune-all"}
        and sum(1 for r in a_records if r.get("event") == "allowed") == 1,
        f"hit_ids={sorted(audit_hit_ids)} recs={a_records[:4]}",
    )

finish()
