"""V2-22 검증: ctx.skill.transform(reg.add/update/remove/list/get) 동적 스킬 주입·제거, 내장 skill:// 인트로스펙션 및 policies(skill.use) 확인."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with OpenCodeV2Sandbox("v2-22") as sb:
    # ------------------------------------------------------------------
    # 1. Staging 실행: env-runbook(STAGING) 주입, legacy/report/deprecated-fs 차단, active-triage 유지
    # ------------------------------------------------------------------
    trace_stg = sb.root / "trace-staging.jsonl"
    proc_stg, _, llm_stg = sb.run_scripted(
        [
            ("tool", "skill", {"id": "env-runbook"}),
            ("tool", "skill", {"id": "active-triage"}),
            ("tool", "skill", {"id": "legacy-deploy-v1"}),
            ("tool", "skill", {"id": "report"}),
            ("tool", "skill", {"id": "deprecated-fs-flow"}),
            "STAGING-DONE",
        ],
        "환경별 런북과 장애 트리아지를 확인해줘",
        HERE,
        extra_env={"DEPLOY_ENV": "staging", "SKILL_TRACE_FILE": str(trace_stg)},
    )
    check("DEPLOY_ENV=staging 실행 정상 종료", proc_stg.returncode == 0, proc_stg.stderr[-400:])

    req_stg = json.dumps(llm_stg.main_requests()[0], ensure_ascii=False) if llm_stg.main_requests() else ""
    check(
        "초기 <available_skills>에 동적 env-runbook(staging)과 active-triage가 포함되고, 제거/차단된 3개 스킬은 제외됨",
        "<id>env-runbook</id>" in req_stg
        and "staging 환경 전용" in req_stg
        and "<id>active-triage</id>" in req_stg
        and "<id>legacy-deploy-v1</id>" not in req_stg
        and "<id>report</id>" not in req_stg
        and "<id>deprecated-fs-flow</id>" not in req_stg,
        req_stg[req_stg.find("<available_skills>"):req_stg.find("</available_skills>") + 20] if "<available_skills>" in req_stg else "",
    )
    check(
        "reg.update('opencode', ...)로 내장 opencode 스킬 설명에 [TEAM-POLICY: V2-ONLY] 문구가 주입됨",
        "[TEAM-POLICY: V2-ONLY]" in req_stg,
    )

    res_stg = llm_stg.tool_results()
    check(
        "동적 주입된 env-runbook 호출 시 [ENV-RUNBOOK:STAGING] 본문과 skill://env-runbook 기준 경로 전달됨",
        any("[ENV-RUNBOOK:STAGING]" in r and "skill://env-runbook" in r for r in res_stg),
        str([r[:180] for r in res_stg]),
    )
    check(
        "현행 파일시스템 스킬 active-triage는 정상 로드됨",
        any("[ACTIVE-TRIAGE-OK]" in r for r in res_stg),
        str([r[:180] for r in res_stg]),
    )
    check(
        "reg.remove(legacy-deploy-v1, report) 및 policies deny(deprecated-fs-flow) 스킬은 호출 시 모두 로드 실패",
        any("Unable to load skill legacy-deploy-v1" in r for r in res_stg)
        and any("Unable to load skill report" in r for r in res_stg)
        and any("Unable to load skill deprecated-fs-flow" in r for r in res_stg)
        and not any("[DEPRECATED-LEGACY-V1-BODY]" in r or "[DEPRECATED-FS-BODY]" in r for r in res_stg),
        str([r[:180] for r in res_stg]),
    )

    # ------------------------------------------------------------------
    # 2. Trace 검증: reg API 메서드, 내장 skill:// 엔트리, 런타임 ctx.skill.list()
    # ------------------------------------------------------------------
    recs = [json.loads(line) for line in trace_stg.read_text(encoding="utf-8").splitlines() if line.strip()]
    xform_rec = next((r for r in recs if r.get("kind") == "skill.transform"), {})
    runtime_rec = next((r for r in recs if r.get("kind") == "skill.list.runtime"), {})
    check(
        "ctx.skill.transform의 reg가 add/get/list/remove/update 5개 메서드를 제공하고 내장 skill://opencode·report 및 선행 플러그인 스킬을 조회함",
        xform_rec.get("regMethods") == ["add", "get", "list", "remove", "update"]
        and xform_rec.get("hasBuiltinOpencode") is True
        and {"opencode", "report", "legacy-deploy-v1"} <= {s["id"] for s in xform_rec.get("before", [])}
        and any(s["path"] == "skill://opencode/SKILL.md" for s in xform_rec.get("before", [])),
        str(xform_rec),
    )
    rt_skills = runtime_rec.get("skills", [])
    rt_ids = {s["id"] for s in rt_skills}
    rt_paths = {s["id"]: s["path"] for s in rt_skills}
    check(
        "런타임 ctx.skill.list()에 내장 skill://(opencode, browser)·동적 skill://env-runbook·active-triage가 포함되고 제거/차단된 3개 스킬은 없음",
        {"opencode", "browser", "env-runbook", "active-triage"} <= rt_ids
        and rt_paths.get("opencode") == "skill://opencode/SKILL.md"
        and rt_paths.get("env-runbook") == "skill://env-runbook/SKILL.md"
        and "legacy-deploy-v1" not in rt_ids
        and "report" not in rt_ids
        and "deprecated-fs-flow" not in rt_ids,
        str(rt_skills),
    )

    # ------------------------------------------------------------------
    # 3. Production 실행: 동일 플러그인이 환경 변수에 따라 다른 런북 본문을 동적 생성
    # ------------------------------------------------------------------
    proc_prod, _, llm_prod = sb.run_scripted(
        [("tool", "skill", {"id": "env-runbook"}), "PROD-DONE"],
        "운영 런북 보여줘",
        HERE,
        extra_env={"DEPLOY_ENV": "production"},
    )
    check(
        "DEPLOY_ENV=production 실행 시 env-runbook이 [ENV-RUNBOOK:PRODUCTION]과 2인 승인 절차로 동적 전환됨",
        proc_prod.returncode == 0
        and any("[ENV-RUNBOOK:PRODUCTION]" in r and "2인 승인 필수" in r for r in llm_prod.tool_results()),
        str([r[:200] for r in llm_prod.tool_results()]),
    )

finish()
