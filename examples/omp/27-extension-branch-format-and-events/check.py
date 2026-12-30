"""OMP-27 검증: 두 확장 파일 간 pi.events 버스, 보호 브랜치 write/edit 차단,
Python(ast.parse, 무 __pycache__)/JSON 문법 피드백, 재귀 시크릿 마스킹, stream.redactPatterns 확인."""
import sys

sys.dont_write_bytecode = True

import json
import pathlib
import shutil
import subprocess

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

SECRET_API = "sk-live-99887766AABBCCDD"
SECRET_GHP = "ghp_ExampleToken1234567890"
SECRET_JWT = "Bearer eyJhbGciOiJIUzI1NiJ9.OMP27SECRET.SIG"
SECRET_INT = "OMP_INTERNAL_TOKEN_998877"


def git(cwd: pathlib.Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        check=True,
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )


def init_temp_repo(repo_dir: pathlib.Path) -> None:
    shutil.copytree(HERE / ".omp", repo_dir / ".omp")
    (repo_dir / "README.md").write_text("# Demo Service\nversion: 1\n", encoding="utf-8")
    (repo_dir / "secrets.txt").write_text(
        f"service=billing\napi={SECRET_API}\ngithub={SECRET_GHP}\nauth={SECRET_JWT}\ninternal={SECRET_INT}\nstatus=healthy\n",
        encoding="utf-8",
    )
    git(repo_dir, "init", "-b", "main")
    git(repo_dir, "config", "user.email", "seminar@example.local")
    git(repo_dir, "config", "user.name", "Seminar Bot")
    git(repo_dir, "add", ".")
    git(repo_dir, "commit", "-m", "initial commit")


with OmpSandbox("omp-27") as sb:
    repo = sb.root / "repo"
    init_temp_repo(repo)
    audit_log = sb.root / "omp-27-audit.jsonl"
    env = {"OMP_AUDIT_LOG": str(audit_log)}

    # 1. 프로젝트 .omp/config.yml의 stream.redactPatterns 설정 반영 확인
    cfg = sb.config_list(repo)
    redact_val = (cfg.get("stream.redactPatterns") or {}).get("value") or []
    check(
        ".omp/config.yml의 stream.redactPatterns가 omp config list --json에 반영됨",
        "sk-live-[A-Za-z0-9]{8,}" in redact_val and "OMP_INTERNAL_TOKEN_[A-Z0-9]{6,}" in redact_val,
        str(cfg.get("stream.redactPatterns")),
    )

    # 2. main 브랜치: read + 재귀 마스킹 허용, write & edit(OMP 패치 포맷) 차단
    proc_main, _, llm_main = sb.run_scripted(
        [
            ("tool", "read", {"path": "README.md"}),
            ("tool", "read", {"path": "secrets.txt"}),
            ("tool", "write", {"path": "blocked.py", "content": "x = 1\n"}),
            ("tool", "edit", {"input": "@@:open README.md\n@@:find\nversion: 1\n@@:rep\nversion: 2\n"}),
            "MAIN-BRANCH-CHECKED",
        ],
        "main 브랜치에서 파일 읽기 및 수정 시도",
        repo,
        extra_env=env,
    )
    main_results = llm_main.tool_results()
    main_all_text = llm_main.all_text()

    check("main 브랜치 실행 정상 종료", proc_main.returncode == 0, proc_main.stderr[-400:])
    check(
        "main 브랜치에서 read(README.md)는 허용됨",
        any("# Demo Service" in r for r in main_results),
        str(main_results)[:400],
    )
    check(
        "tool_result 재귀 시크릿 마스킹이 4종 비밀값을 치환하고 원본은 모델 요청 어디에도 노출되지 않음",
        any("[REDACTED:API_KEY]" in r and "[REDACTED:GITHUB_PAT]" in r and "[REDACTED:INTERNAL_TOKEN]" in r for r in main_results)
        and any("status=healthy" in r for r in main_results)
        and all(secret not in main_all_text for secret in (SECRET_API, SECRET_GHP, "OMP27SECRET", SECRET_INT)),
        str(main_results)[:500],
    )
    check(
        "main 브랜치에서 write(blocked.py)와 edit(README.md)가 [vcs-guard]로 차단되고 디스크 변경 없음",
        sum(1 for r in main_results if "[vcs-guard]" in r and "main" in r) >= 2
        and not (repo / "blocked.py").exists()
        and "version: 1" in (repo / "README.md").read_text(encoding="utf-8"),
        str(main_results)[:500],
    )

    # 3. feature/demo 브랜치: write/edit 허용 + Python(ast.parse) / JSON(JSON.parse) 검증
    git(repo, "checkout", "-b", "feature/demo")

    proc_feat, _, llm_feat = sb.run_scripted(
        [
            ("tool", "write", {"path": "bad.py", "content": "def broken(:\n    return 1\n"}),
            ("tool", "write", {"path": "bad.json", "content": '{"service": "billing", }\n'}),
            ("tool", "write", {"path": "good.py", "content": "def add(a: int, b: int) -> int:\n    return a + b\n"}),
            ("tool", "edit", {"input": "@@:open good.py\n@@:find\n    return a + b\n@@:rep\n    return a + b + 1\n"}),
            ("tool", "write", {"path": "good.json", "content": '{"service": "billing", "ok": true}\n'}),
            "FEATURE-BRANCH-DONE",
        ],
        "feature/demo 브랜치에서 Python/JSON 파일 작성 및 수정",
        repo,
        extra_env=env,
    )
    feat_results = llm_feat.tool_results()

    check("feature/demo 브랜치 실행 정상 종료", proc_feat.returncode == 0, proc_feat.stderr[-400:])
    check(
        "bad.py 작성 시 ast.parse 오류([FORMAT-GUARD:ERROR])가 주입되고 __pycache__는 생성되지 않음",
        any("[FORMAT-GUARD:ERROR]" in r and "bad.py" in r for r in feat_results)
        and not list(repo.rglob("__pycache__")),
        str(feat_results)[:500],
    )
    check(
        "bad.json 작성 시 JSON.parse 오류([FORMAT-GUARD:ERROR])가 tool_result에 주입됨",
        any("[FORMAT-GUARD:ERROR]" in r and "bad.json" in r for r in feat_results),
        str(feat_results)[:500],
    )
    check(
        "정상 good.py(write + edit)와 good.json은 [FORMAT-GUARD:OK] 통과 및 디스크 반영",
        sum(1 for r in feat_results if "[FORMAT-GUARD:OK]" in r) == 3
        and "return a + b + 1" in (repo / "good.py").read_text(encoding="utf-8")
        and json.loads((repo / "good.json").read_text(encoding="utf-8")).get("ok") is True,
        str(feat_results)[:600],
    )

    # 4. 두 번째 확장(02-audit-listener.ts)이 pi.events 버스로 수신해 기록한 JSONL 감사 로그 검증
    audit_records = [
        json.loads(line)
        for line in audit_log.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ] if audit_log.exists() else []
    counts: dict[str, int] = {}
    for rec in audit_records:
        k = str(rec.get("kind"))
        counts[k] = counts.get(k, 0) + 1

    check(
        "02-audit-listener.ts가 pi.events('guard:event')로 모든 이벤트 유형을 OMP_AUDIT_LOG에 기록함",
        counts.get("branch_blocked") == 2
        and counts.get("branch_allowed") == 5
        and counts.get("lint_error") == 2
        and counts.get("lint_ok") == 3
        and counts.get("secret_redacted", 0) >= 1
        and all(r.get("source") == "02-audit-listener" for r in audit_records),
        f"counts={counts}, total={len(audit_records)}",
    )
    check(
        "감사 로그 레코드에 양수 seq와 ISO 타임스탬프가 빠짐없이 포함됨",
        len(audit_records) >= 13 and all(isinstance(r.get("seq"), int) and r["seq"] >= 1 and "T" in str(r.get("ts")) for r in audit_records),
        str(audit_records[:3]),
    )

finish()
