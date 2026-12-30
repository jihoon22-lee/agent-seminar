"""PI-33 검증: 동일 릴리스 준비 상태 감사 업무를 Pi 3가지 확장 메커니즘(Skill / Codemode MCP / TS Extension)으로 구현·비교."""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
DIR_A = HERE / "a-skill"
DIR_B = HERE / "b-codemode-mcp"
DIR_C = HERE / "c-extension"


def extract_json(text: str) -> dict[str, Any]:
    s = text.strip()
    start = s.find("{")
    end = s.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"JSON not found in: {s[:200]}")
    return json.loads(s[start : end + 1])


def tools_schema_bytes(req: dict[str, Any]) -> int:
    return len(json.dumps(req.get("tools", []), ensure_ascii=False).encode("utf-8"))


# 1. Way 1: Skill (SKILL.md + bash 스크립트)
with PiSandbox("pi-33-skill") as sb_a:
    proc_a, _, llm_a = sb_a.run_scripted(
        [
            ("tool", "bash", {"command": "python3 .pi/skills/release-audit/scripts/release_audit.py --release v2.4.0-ready"}),
            ("tool", "bash", {"command": "python3 .pi/skills/release-audit/scripts/release_audit.py --release v2.5.0-broken"}),
            "SKILL-AUDIT-DONE",
        ],
        "/skill:release-audit v2.4.0-ready와 v2.5.0-broken을 감사해 줘",
        DIR_A,
        approve=True,
    )
    reqs_a = llm_a.main_requests()
    tools_a = llm_a.tool_names(reqs_a[0]) if reqs_a else []
    bytes_a = tools_schema_bytes(reqs_a[0]) if reqs_a else 0
    req0_a = json.dumps(reqs_a[0], ensure_ascii=False) if reqs_a else ""
    res_a = llm_a.tool_results()

    check(
        "Way 1 (Skill): 정상 실행 및 /skill:release-audit 본문이 프롬프트에 확장됨",
        proc_a.returncode == 0 and "release_audit.py" in req0_a and len(res_a) == 2,
        f"rc={proc_a.returncode} res_count={len(res_a)} stderr={proc_a.stderr[-300:]}",
    )
    a_pass = extract_json(res_a[0])
    a_fail = extract_json(res_a[1])
    check(
        "Way 1 (Skill) 판정 정확: v2.4.0-ready=PASS, v2.5.0-broken=FAIL(4항목 모두 실패)",
        a_pass.get("verdict") == "PASS"
        and a_pass.get("failed_checks") == []
        and a_fail.get("verdict") == "FAIL"
        and a_fail.get("failed_checks") == ["version_semver", "changelog_entry", "tests_passed", "no_secrets"],
        f"pass={a_pass} fail={a_fail}",
    )

# 2. Way 2: QuickJS Codemode MCP (exposure: "codemode", 6개 MCP 도구를 단일 codemode 턴으로 배치 실행)
CODEMODE_SCRIPT = """
const [r1, r2] = await Promise.all([
  tools.mcp__release_auditor__audit_release({ release: "v2.4.0-ready" }),
  tools.mcp__release_auditor__audit_release({ release: "v2.5.0-broken" }),
]);
return {
  ready: JSON.parse(r1.content[0].text),
  broken: JSON.parse(r2.content[0].text),
};
""".strip()

with PiSandbox("pi-33-codemode") as sb_b:
    proc_b, _, llm_b = sb_b.run_scripted(
        [
            ("tool", "codemode", {"code": CODEMODE_SCRIPT}),
            "CODEMODE-AUDIT-DONE",
        ],
        "v2.4.0-ready와 v2.5.0-broken을 release-auditor MCP로 감사해 줘",
        DIR_B,
        approve=True,
    )
    reqs_b = llm_b.main_requests()
    tools_b = llm_b.tool_names(reqs_b[0]) if reqs_b else []
    bytes_b = tools_schema_bytes(reqs_b[0]) if reqs_b else 0
    res_b = llm_b.tool_results()

    check(
        "Way 2 (Codemode MCP): codemode 도구 1개만 추가 노출되고 개별 6개 mcp__release_auditor__* 스키마는 비노출",
        proc_b.returncode == 0
        and "codemode" in tools_b
        and not any(t.startswith("mcp__release_auditor__") for t in tools_b),
        f"rc={proc_b.returncode} tools_b={tools_b} stderr={proc_b.stderr[-300:]}",
    )
    b_bundle = extract_json(res_b[0])
    b_pass = b_bundle.get("ready", {})
    b_fail = b_bundle.get("broken", {})
    check(
        "Way 2 (Codemode MCP): 단일 codemode 턴(Promise.all)으로 두 릴리스 일괄 감사 성공",
        len(reqs_b) == 2
        and b_pass.get("verdict") == "PASS"
        and b_fail.get("verdict") == "FAIL"
        and b_fail.get("failed_checks") == ["version_semver", "changelog_entry", "tests_passed", "no_secrets"],
        f"turns={len(reqs_b)} bundle={b_bundle}",
    )

# 3. Way 3: TypeScript Extension (pi.registerTool({ name: "release_audit" }))
with PiSandbox("pi-33-extension") as sb_c:
    proc_c, _, llm_c = sb_c.run_scripted(
        [
            ("tool", "release_audit", {"release": "v2.4.0-ready"}),
            ("tool", "release_audit", {"release": "v2.5.0-broken"}),
            "EXTENSION-AUDIT-DONE",
        ],
        "v2.4.0-ready와 v2.5.0-broken을 release_audit 도구로 감사해 줘",
        DIR_C,
        approve=True,
    )
    reqs_c = llm_c.main_requests()
    tools_c = llm_c.tool_names(reqs_c[0]) if reqs_c else []
    bytes_c = tools_schema_bytes(reqs_c[0]) if reqs_c else 0
    res_c = llm_c.tool_results()

    check(
        "Way 3 (TS Extension): 인프로세스 커스텀 도구 release_audit가 최상위 도구 목록에 직접 노출됨",
        proc_c.returncode == 0 and "release_audit" in tools_c and "codemode" not in tools_c,
        f"rc={proc_c.returncode} tools_c={tools_c} stderr={proc_c.stderr[-300:]}",
    )
    c_pass = extract_json(res_c[0])
    c_fail = extract_json(res_c[1])
    check(
        "Way 3 (TS Extension) 판정 정확: v2.4.0-ready=PASS, v2.5.0-broken=FAIL(4항목 모두 실패)",
        c_pass.get("verdict") == "PASS"
        and c_pass.get("failed_checks") == []
        and c_fail.get("verdict") == "FAIL"
        and c_fail.get("failed_checks") == ["version_semver", "changelog_entry", "tests_passed", "no_secrets"],
        f"pass={c_pass} fail={c_fail}",
    )

# 4. 결정론적 결과 100% 일치 확인 (3방식 모두 구조화 JSON 완전 동일)
check(
    "결정론 100% 일치: 세 방식의 v2.4.0-ready PASS 판정 JSON이 키·값 단위로 완전히 동일함",
    a_pass == b_pass == c_pass,
    f"a={a_pass}\nb={b_pass}\nc={c_pass}",
)
check(
    "결정론 100% 일치: 세 방식의 v2.5.0-broken FAIL 판정 JSON(4개 세부 항목)이 완전히 동일함",
    a_fail == b_fail == c_fail,
    f"a={a_fail}\nb={b_fail}\nc={c_fail}",
)

# 5. 도구 수, tools JSON 스키마 바이트 크기, LLM 턴 수 실측 비교
check(
    "도구 수 비교: Skill(4개 기본 도구) < Extension(5개, +release_audit) == Codemode MCP(5개, 6개 MCP 도구를 codemode 1개로 집약)",
    len(tools_a) == 4 and len(tools_b) == 5 and len(tools_c) == 5,
    f"counts: a={len(tools_a)}({tools_a}), b={len(tools_b)}({tools_b}), c={len(tools_c)}({tools_c})",
)
check(
    "tools JSON 스키마 바이트 크기 차이: Skill(최소) < Extension(단일 커스텀 도구) < Codemode MCP(codemode 설명 스키마)",
    bytes_a < bytes_c < bytes_b,
    f"bytes: a-skill={bytes_a}B, c-extension={bytes_c}B, b-codemode-mcp={bytes_b}B",
)
check(
    "LLM 턴 효율 비교: Codemode MCP(2턴: 배치 1회+응답) < Skill(3턴) == Extension(3턴)",
    len(reqs_b) < len(reqs_a) and len(reqs_b) < len(reqs_c),
    f"turns: a-skill={len(reqs_a)}, b-codemode-mcp={len(reqs_b)}, c-extension={len(reqs_c)}",
)

print(
    f"INFO 실측 비교 | "
    f"Way1(Skill): tools={len(tools_a)}, schema={bytes_a}B, turns={len(reqs_a)} | "
    f"Way2(Codemode MCP): tools={len(tools_b)}, schema={bytes_b}B, turns={len(reqs_b)} | "
    f"Way3(TS Extension): tools={len(tools_c)}, schema={bytes_c}B, turns={len(reqs_c)}",
    flush=True,
)

finish()
