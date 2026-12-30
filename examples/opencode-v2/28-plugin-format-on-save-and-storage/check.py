"""V2-28 검증: execute.after 자동 문법·린트 피드백 주입 및 ctx.storage(get/set/scan) 프로세스 간 영속성."""
from __future__ import annotations

import json
import pathlib
import shutil
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def read_jsonl(path: pathlib.Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


tmp_root = pathlib.Path(tempfile.mkdtemp(prefix="v2-28-storage-"))
try:
    proj = tmp_root / "workspace"
    proj.mkdir()
    shutil.copytree(HERE / ".opencode", proj / ".opencode")
    shutil.copytree(HERE / "scripts", proj / "scripts")
    log_path = proj / "logs" / "storage-audit.jsonl"

    with OpenCodeV2Sandbox("v2-28") as sb:
        # 1차 실행: 문제 있는 .py 작성 -> edit로 수정 -> 깨진 .json 작성 -> 비대상 .txt 작성
        proc1, _, llm1 = sb.run_scripted(
            [
                (
                    "tool",
                    "write",
                    {
                        "path": str(proj / "app.py"),
                        "content": "import os\n\ndef run():\n    breakpoint()\n    return 42\n",
                    },
                ),
                (
                    "tool",
                    "edit",
                    {
                        "path": str(proj / "app.py"),
                        "oldString": "import os\n\ndef run():\n    breakpoint()\n    return 42\n",
                        "newString": "def run():\n    return 42\n",
                    },
                ),
                (
                    "tool",
                    "write",
                    {
                        "path": str(proj / "config.json"),
                        "content": '{"z": 1, "a": 2,}\n',
                    },
                ),
                (
                    "tool",
                    "write",
                    {
                        "path": str(proj / "notes.txt"),
                        "content": "plain text file\n",
                    },
                ),
                "RUN1-DONE",
            ],
            "app.py와 config.json을 작성하고 린트 결과를 반영해줘",
            proj,
        )
        check("1차 opencode run 정상 종료", proc1.returncode == 0, proc1.stderr[-400:])
        res1 = llm1.tool_results()

        check(
            "write app.py 직후 미사용 import와 breakpoint() 진단이 [auto-check]로 모델에게 전달됨",
            any(
                "[auto-check] app.py: 문제 2건 발견" in r
                and "미사용 import 'os'" in r
                and "breakpoint()" in r
                and "누적 검사 1회" in r
                for r in res1
            ),
            str(res1)[:700],
        )
        check(
            "edit app.py 수정 직후 '문제 없음'과 '누적 검사 2회' 피드백이 모델에게 전달됨",
            any("[auto-check] app.py: 문제 없음" in r and "누적 검사 2회" in r for r in res1),
            str(res1)[:700],
        )
        check(
            "깨진 JSON(config.json) 작성 직후 JSON 문법 오류 피드백이 전달됨",
            any("[auto-check] config.json: 문제 1건 발견" in r and "JSON 문법 오류" in r for r in res1),
            str(res1)[:700],
        )
        check(
            "비대상 확장자(notes.txt)는 자동 검사를 건너뛰어 [auto-check] 피드백이 붙지 않음",
            (proj / "notes.txt").exists() and not any("notes.txt" in r and "[auto-check]" in r for r in res1),
            str(res1)[:500],
        )

        # 2차 실행(별도 opencode 프로세스): 같은 샌드박스에서 ctx.storage 영속성 검증!
        # config.json을 올바르고 정렬된 JSON으로 수정하면 누적 검사 횟수가 1 -> 2로 이어져야 한다.
        proc2, _, llm2 = sb.run_scripted(
            [
                (
                    "tool",
                    "edit",
                    {
                        "path": str(proj / "config.json"),
                        "oldString": '{"z": 1, "a": 2,}\n',
                        "newString": '{"a": 2, "z": 1}\n',
                    },
                ),
                "RUN2-DONE",
            ],
            "config.json 문법 오류를 수정해줘",
            proj,
        )
        check("2차 opencode run(별도 프로세스) 정상 종료", proc2.returncode == 0, proc2.stderr[-400:])
        res2 = llm2.tool_results()
        check(
            "2차 프로세스에서도 ctx.storage가 유지되어 config.json 수정 결과가 '누적 검사 2회 · 정상 1회'로 보고됨",
            any("[auto-check] config.json: 문제 없음" in r and "누적 검사 2회 · 정상 1회" in r for r in res2),
            str(res2)[:600],
        )

        recs = read_jsonl(log_path)
        boot_scans = [r for r in recs if r.get("kind") == "boot.scan"]
        check(
            "2차 부팅 시 ctx.storage.scan({ prefix: 'file:' })가 1차에서 저장한 file:app.py와 file:config.json을 복원함",
            len(boot_scans) >= 2
            and {"file:app.py", "file:config.json"} <= set(boot_scans[-1].get("trackedFiles", [])),
            str(boot_scans),
        )
        final_checks = [r for r in recs if r.get("kind") == "check.after"]
        last_cfg = final_checks[-1] if final_checks else {}
        check(
            "최종 storage 레코드에 config.json의 2회 이력(issues -> clean)과 scan 키 목록이 정확히 저장됨",
            last_cfg.get("file") == "config.json"
            and last_cfg.get("record", {}).get("totalChecks") == 2
            and last_cfg.get("record", {}).get("issueChecks") == 1
            and last_cfg.get("record", {}).get("cleanChecks") == 1
            and [h.get("status") for h in last_cfg.get("record", {}).get("history", [])] == ["issues", "clean"]
            and set(last_cfg.get("scannedKeys", [])) == {"file:app.py", "file:config.json"},
            str(last_cfg),
        )
finally:
    shutil.rmtree(tmp_root, ignore_errors=True)

finish()
