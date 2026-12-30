"""V2-32 검증: 같은 업무(릴리스 티켓 검증 + 배포 노트 생성)를 Skill / Code Mode MCP / Plugin Tool 3가지 방식으로 실행·비교."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
DIR_A = HERE / "a-skill"
DIR_B = HERE / "b-mcp"
DIR_C = HERE / "c-plugin"


def extract_json_payload(text: str) -> dict:
    """도구 결과 문자열에서 JSON 객체를 파싱한다."""
    s = text.strip()
    start = s.find("{")
    end = s.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"JSON not found in: {s[:200]}")
    return json.loads(s[start : end + 1])


# 1. 세 방식의 기준 데이터(tickets.json) 동일성 확인
t_a = (DIR_A / ".opencode" / "skills" / "release-check" / "tickets.json").read_text(encoding="utf-8")
t_b = (DIR_B / "tickets.json").read_text(encoding="utf-8")
t_c = (DIR_C / "tickets.json").read_text(encoding="utf-8")
check("세 방식의 기준 데이터(tickets.json)가 바이트 단위로 동일함", t_a == t_b == t_c)

# 2. (a) Skill-only: skill 로드 -> shell 스크립트 실행 (READY + BLOCKED 2건)
with OpenCodeV2Sandbox("v2-32-skill") as sb_a:
    proc_a, _, llm_a = sb_a.run_scripted(
        [
            ("tool", "skill", {"id": "release-check"}),
            (
                "tool",
                "shell",
                {
                    "command": "python3 .opencode/skills/release-check/scripts/release_validate.py --release v2.8.0",
                    "description": "validate v2.8.0",
                },
            ),
            (
                "tool",
                "shell",
                {
                    "command": "python3 .opencode/skills/release-check/scripts/release_validate.py --release v2.9.0-rc1",
                    "description": "validate v2.9.0-rc1",
                },
            ),
            "SKILL-DONE",
        ],
        "v2.8.0과 v2.9.0-rc1 릴리스 검증 및 배포 노트 생성",
        DIR_A,
    )
    req_a = llm_a.main_requests()[0]
    tools_a = llm_a.tool_names(req_a)
    res_a = llm_a.tool_results()
    check("(a) Skill 방식 정상 실행 + release-check 스킬 본문 로드됨", proc_a.returncode == 0 and any("release_validate.py" in r for r in res_a), str(res_a)[:500])
    a_ready = extract_json_payload(res_a[1])
    a_blocked = extract_json_payload(res_a[2])
    check(
        "(a) Skill 판정 정확: v2.8.0=READY(3건), v2.9.0-rc1=BLOCKED(블로커 2건: REL-304/REL-305)",
        a_ready.get("verdict") == "READY"
        and a_ready.get("total") == 3
        and a_blocked.get("verdict") == "BLOCKED"
        and a_blocked.get("blocker_count") == 2,
        f"ready={a_ready} blocked={a_blocked}",
    )

# 3. (b) MCP Code Mode: 단일 execute 호출 안에서 두 릴리스 일괄 검증!
with OpenCodeV2Sandbox("v2-32-mcp") as sb_b:
    code = (
        'const r1 = await tools.tickets.validate_release({ release: "v2.8.0" });\n'
        'const r2 = await tools.tickets.validate_release({ release: "v2.9.0-rc1" });\n'
        'return { ready: r1, blocked: r2 };'
    )
    proc_b, _, llm_b = sb_b.run_scripted(
        [
            ("tool", "execute", {"code": code}),
            "MCP-DONE",
        ],
        "v2.8.0과 v2.9.0-rc1 릴리스 검증 및 배포 노트 생성",
        DIR_B,
    )
    req_b = llm_b.main_requests()[0]
    tools_b = llm_b.tool_names(req_b)
    res_b = llm_b.tool_results()
    check(
        "(b) MCP Code Mode: 모델 도구 목록에 execute가 노출되고 개별 MCP 도구(tickets_*)는 상시 스키마를 오염시키지 않음",
        proc_b.returncode == 0
        and "execute" in tools_b
        and not any(t.startswith("tickets_") for t in tools_b),
        f"tools_b={tools_b}",
    )
    # execute 결과 파싱 (MCP text content 또는 래핑된 JSON 모두 지원)
    b_raw = extract_json_payload(res_b[0])
    def unwrap_mcp(obj: object) -> dict:
        if isinstance(obj, dict) and "verdict" in obj:
            return obj
        if isinstance(obj, dict) and isinstance(obj.get("content"), list):
            for part in obj["content"]:
                if isinstance(part, dict) and isinstance(part.get("text"), str):
                    return json.loads(part["text"])
        if isinstance(obj, str):
            return json.loads(obj)
        return {}

    b_ready = unwrap_mcp(b_raw.get("ready"))
    b_blocked = unwrap_mcp(b_raw.get("blocked"))
    check(
        "(b) MCP Code Mode 단일 execute 호출로 두 릴리스(READY + BLOCKED) 일괄 판정 성공",
        b_ready.get("verdict") == "READY"
        and b_ready.get("total") == 3
        and b_blocked.get("verdict") == "BLOCKED"
        and b_blocked.get("blocker_count") == 2,
        f"b_raw={str(b_raw)[:500]}",
    )

# 4. (c) Plugin Custom Tool: ctx.tool.transform 으로 직접 등록된 release_validate 호출
with OpenCodeV2Sandbox("v2-32-plugin") as sb_c:
    proc_c, _, llm_c = sb_c.run_scripted(
        [
            ("tool", "release_validate", {"release": "v2.8.0"}),
            ("tool", "release_validate", {"release": "v2.9.0-rc1"}),
            "PLUGIN-DONE",
        ],
        "v2.8.0과 v2.9.0-rc1 릴리스 검증 및 배포 노트 생성",
        DIR_C,
    )
    req_c = llm_c.main_requests()[0]
    tools_c = llm_c.tool_names(req_c)
    res_c = llm_c.tool_results()
    check(
        "(c) Plugin Tool: options.codemode=false 로 release_validate가 모델 최상위 도구 목록에 직접 노출됨",
        proc_c.returncode == 0 and "release_validate" in tools_c,
        f"tools_c={tools_c}",
    )
    c_ready = extract_json_payload(res_c[0])
    c_blocked = extract_json_payload(res_c[1])
    check(
        "(c) Plugin Tool 판정 정확: v2.8.0=READY(3건), v2.9.0-rc1=BLOCKED(블로커 2건)",
        c_ready.get("verdict") == "READY"
        and c_ready.get("total") == 3
        and c_blocked.get("verdict") == "BLOCKED"
        and c_blocked.get("blocker_count") == 2,
        f"ready={c_ready} blocked={c_blocked}",
    )

# 5. 세 방식 간 100% 결정론적 출력 일치 & 도구/컨텍스트 가시성 비교
check(
    "결정론 일치: 세 방식(Skill / MCP / Plugin)의 v2.8.0·v2.9.0-rc1 배포 노트 문자열이 100% 동일함",
    a_ready["notes"] == b_ready["notes"] == c_ready["notes"]
    and a_blocked["notes"] == b_blocked["notes"] == c_blocked["notes"],
    f"a={a_ready['notes']!r}\nb={b_ready['notes']!r}\nc={c_ready['notes']!r}",
)

schema_chars_a = len(json.dumps(req_a.get("tools", []), ensure_ascii=False))
schema_chars_b = len(json.dumps(req_b.get("tools", []), ensure_ascii=False))
schema_chars_c = len(json.dumps(req_c.get("tools", []), ensure_ascii=False))
check(
    "가시성 대조: Skill(release_validate 미노출) vs MCP(execute 1개로 집약) vs Plugin(release_validate 직접 노출)",
    ("release_validate" not in tools_a)
    and ("execute" in tools_b and "release_validate" not in tools_b)
    and ("release_validate" in tools_c),
    f"tools_a={len(tools_a)}({schema_chars_a}B) tools_b={len(tools_b)}({schema_chars_b}B) tools_c={len(tools_c)}({schema_chars_c}B)",
)
print(
    f"INFO 도구 수 / 스키마 크기 비교: "
    f"a-skill={len(tools_a)}개({schema_chars_a}자) | "
    f"b-mcp={len(tools_b)}개({schema_chars_b}자, 1회 execute로 2개 릴리스 배치 처리) | "
    f"c-plugin={len(tools_c)}개({schema_chars_c}자, release_validate 직접 노출)",
    flush=True,
)

finish()
