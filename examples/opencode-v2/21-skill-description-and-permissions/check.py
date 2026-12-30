"""V2-21 검증: 스킬 description 품질 대조 + v2 permissions(allow/deny/ask/순서/에이전트 오버라이드) + disable-model-invocation + ctx.skill.list() 확인."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
VAR_BAD = HERE / "variant-bad"
VAR_GOOD = HERE / "variant-good"
GOV = HERE / "governance"

with OpenCodeV2Sandbox("v2-21") as sb:
    # ------------------------------------------------------------------
    # Part A: description 대조 (variant-bad vs variant-good)
    # ------------------------------------------------------------------
    proc_bad, _, llm_bad = sb.run_scripted(["OK"], "블루문이 뭐야?", VAR_BAD)
    proc_good, _, llm_good = sb.run_scripted(["OK"], "블루문이 뭐야?", VAR_GOOD)
    req_bad = json.dumps(llm_bad.main_requests()[0], ensure_ascii=False) if llm_bad.main_requests() else ""
    req_good = json.dumps(llm_good.main_requests()[0], ensure_ascii=False) if llm_good.main_requests() else ""

    check("variant-bad/good 모두 정상 종료", proc_bad.returncode == 0 and proc_good.returncode == 0)
    check(
        "점진적 공개: 두 변형 모두 초기 요청에 본문([TEAM-GLOSSARY-BODY])을 넣지 않고 메타데이터만 전달",
        "<id>team-glossary</id>" in req_bad
        and "<id>team-glossary</id>" in req_good
        and "[TEAM-GLOSSARY-BODY]" not in req_bad
        and "[TEAM-GLOSSARY-BODY]" not in req_good,
        f"bad_has_id={'team-glossary' in req_bad}, good_has_id={'team-glossary' in req_good}",
    )
    check(
        "variant-good은 한국어 트리거 문구(블루문/팀 용어)를 노출하고 variant-bad는 모호한 설명만 노출",
        "블루문" in req_good and "팀 용어" in req_good
        and "팀 업무에 도움을 줍니다." in req_bad and "블루문" not in req_bad.split("<available_skills>")[1].split("</available_skills>")[0],
    )

    # ------------------------------------------------------------------
    # Part B: governance — 기본 build 에이전트 (--auto) + ctx.skill.list()
    # ------------------------------------------------------------------
    inv_file = sb.root / "skill-inventory.json"
    proc_gov, _, llm_gov = sb.run_scripted(
        [
            ("tool", "skill", {"id": "safe-check"}),
            ("tool", "skill", {"id": "deploy-prod"}),
            ("tool", "skill", {"id": "nightly-cleanup"}),
            ("tool", "skill", {"id": "audit-billing"}),
            "DONE",
        ],
        "스킬 권한 점검",
        GOV,
        extra_env={"SKILL_INVENTORY_FILE": str(inv_file)},
    )
    check("governance 기본 에이전트(--auto) 실행 정상 종료", proc_gov.returncode == 0, proc_gov.stderr[-400:])

    req_gov = json.dumps(llm_gov.main_requests()[0], ensure_ascii=False) if llm_gov.main_requests() else ""
    check(
        "초기 <available_skills>에 safe-check/audit-billing은 보이고, deploy-prod(deny)·nightly-cleanup(disable-model-invocation)·scratch-notes(no-desc)는 숨겨짐",
        "<id>safe-check</id>" in req_gov
        and "<id>audit-billing</id>" in req_gov
        and "<id>deploy-prod</id>" not in req_gov
        and "<id>nightly-cleanup</id>" not in req_gov
        and "<id>scratch-notes</id>" not in req_gov,
        req_gov[req_gov.find("<available_skills>"):req_gov.find("</available_skills>") + 20] if "<available_skills>" in req_gov else "",
    )

    res_gov = llm_gov.tool_results()
    check(
        "허용된 safe-check와 --auto 승인의 audit-billing은 본문이 정상 로드됨",
        any("[SAFE-CHECK-BODY]" in r for r in res_gov) and any("[AUDIT-BILLING-BODY]" in r for r in res_gov),
        str([r[:140] for r in res_gov]),
    )
    check(
        "deny된 deploy-prod는 --auto 옵션으로도 차단됨(permission.rejected)",
        any("permission.rejected" in r and "Permission denied: skill" in r for r in res_gov)
        and not any("[DEPLOY-PROD-BODY]" in r for r in res_gov),
        str([r[:160] for r in res_gov]),
    )
    check(
        "disable-model-invocation: true(nightly-cleanup)는 목록 숨김만 수행하며 직접 호출은 차단하지 못함",
        any("[NIGHTLY-CLEANUP-BODY]" in r for r in res_gov),
        str([r[:160] for r in res_gov]),
    )

    # ctx.skill.list() visibility check
    inv_data = json.loads(inv_file.read_text(encoding="utf-8")) if inv_file.exists() else []
    inv_by_id = {item["id"]: item for item in inv_data}
    check(
        "플러그인 ctx.skill.list()는 deny된 deploy-prod 포함 모든 프로젝트 스킬과 nightly-cleanup의 autoinvoke:false를 조회 가능",
        {"safe-check", "deploy-prod", "audit-billing", "nightly-cleanup", "scratch-notes"} <= set(inv_by_id)
        and inv_by_id.get("nightly-cleanup", {}).get("autoinvoke") is False,
        str(inv_data),
    )

    # ------------------------------------------------------------------
    # Part C: ask 규칙(--auto 없음) + last-match-wins 역순 + release 에이전트 오버라이드
    # ------------------------------------------------------------------
    with FakeLLM(script=[("tool", "skill", {"id": "audit-billing"}), ("tool", "skill", {"id": "safe-check"}), "DONE"]) as llm_noauto:
        env = {"OPENCODE_CONFIG_CONTENT": json.dumps(llm_noauto.opencode_provider_config())}
        proc_noauto = sb.opencode(["run", "-m", "fake/echo", "--format", "json", "--archived", "ask test"], GOV, extra_env=env)
        res_noauto = llm_noauto.tool_results()
        check(
            "ask 규칙(audit-billing)은 --auto 없는 비대화형 실행에서 자동 거절되고 safe-check만 로드됨",
            proc_noauto.returncode == 0
            and any("permission.rejected" in r for r in res_noauto)
            and not any("[AUDIT-BILLING-BODY]" in r for r in res_noauto)
            and any("[SAFE-CHECK-BODY]" in r for r in res_noauto),
            str([r[:160] for r in res_noauto]),
        )

    # Reversed rule order overlay: deploy-* deny FIRST, then * allow LAST -> deploy-prod becomes allowed
    reversed_overlay = {
        "permissions": [
            {"action": "skill", "resource": "deploy-*", "effect": "deny"},
            {"action": "skill", "resource": "*", "effect": "allow"},
        ]
    }
    _, _, llm_rev = sb.run_scripted(
        [("tool", "skill", {"id": "deploy-prod"}), "DONE"],
        "rule order check",
        GOV,
        extra_env={"OPENCODE_CONFIG_CONTENT": json.dumps(reversed_overlay)},
    )
    check(
        "last-match-wins: deploy-* deny 뒤에 * allow를 두면 deny가 무력화되어 deploy-prod가 로드됨",
        any("[DEPLOY-PROD-BODY]" in r for r in llm_rev.tool_results()),
        str([r[:160] for r in llm_rev.tool_results()]),
    )

    # Custom agent `release` overrides project deny
    proc_rel, _, llm_rel = sb.run_scripted(
        [("tool", "skill", {"id": "deploy-prod"}), "DONE"],
        "release deploy check",
        GOV,
        extra_args=["--agent", "release"],
    )
    req_rel = json.dumps(llm_rel.main_requests()[0], ensure_ascii=False) if llm_rel.main_requests() else ""
    check(
        "--agent release는 프로젝트 deny를 덮어써 deploy-prod가 목록에 보이고 본문도 정상 로드됨",
        proc_rel.returncode == 0
        and "<id>deploy-prod</id>" in req_rel
        and any("[DEPLOY-PROD-BODY]" in r for r in llm_rel.tool_results()),
        str([r[:160] for r in llm_rel.tool_results()]),
    )

finish()
