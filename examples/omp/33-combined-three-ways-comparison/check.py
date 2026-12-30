"""OMP-33 검증: 동일 4종 릴리스 감사를 Skill / stdio MCP / TS Extension (+ 보너스 eval Python 셀)으로 비교 실측."""
from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
DIR_A = HERE / "a-skill"
DIR_B = HERE / "b-mcp"
DIR_C = HERE / "c-extension"

# tools.commands: false 는 MCP/확장 도구 스키마를 req.tools JSON에 직접 노출시켜
# 세 확장 방식의 순수 도구 수·스키마 바이트 오버헤드를 정밀 비교하게 해준다.
DIRECT_SCHEMA_CFG = "tools:\n  commands: false\n"


def extract_json(text: str) -> dict[str, Any]:
    s = text.strip()
    start = s.find("{")
    end = s.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"JSON not found in: {s[:200]}")
    return json.loads(s[start : end + 1])


def tools_schema_bytes(req: dict[str, Any]) -> int:
    return len(json.dumps(req.get("tools", []), ensure_ascii=False).encode("utf-8"))


def measure_toks(sb: OmpSandbox, cwd: pathlib.Path, label: str) -> dict[str, int]:
    sys_prompt = sb.render_system(cwd, ["-p"])
    tmp_file = sb.root / f"sys-{label}.txt"
    tmp_file.write_text(sys_prompt, encoding="utf-8")
    proc = sb.omp(["toks", str(tmp_file), "--json"], cwd)
    if proc.returncode != 0:
        raise RuntimeError(f"omp toks failed ({label}): {proc.stderr}")
    data = json.loads(proc.stdout)
    by_enc = {e["encoding"]: int(e["tokens"]) for e in data.get("encodings", [])}
    return {
        "bytes": int(data.get("bytes", 0)),
        "o200k": by_enc.get("O200kBase", 0),
        "claude": by_enc.get("Claude", by_enc.get("Cl100kBase", 0)),
    }


# 1. Way 1: Skill (.omp/skills/release-audit/SKILL.md + bash Python 스크립트)
with OmpSandbox("omp-33-skill", config_yml=DIRECT_SCHEMA_CFG) as sb_a:
    toks_a = measure_toks(sb_a, DIR_A, "skill")
    proc_a, _, llm_a = sb_a.run_scripted(
        [
            ("tool", "bash", {"command": "python3 .omp/skills/release-audit/scripts/release_audit.py --release v2.4.0-ready"}),
            ("tool", "bash", {"command": "python3 .omp/skills/release-audit/scripts/release_audit.py --release v2.5.0-broken"}),
            "SKILL-AUDIT-DONE",
        ],
        "release-audit 스킬로 v2.4.0-ready와 v2.5.0-broken을 감사해 줘",
        DIR_A,
    )
    reqs_a = llm_a.main_requests()
    tools_a = llm_a.tool_names(reqs_a[0]) if reqs_a else []
    bytes_a = tools_schema_bytes(reqs_a[0]) if reqs_a else 0
    sys_a = llm_a.message_text(reqs_a[0]["messages"][0]) if reqs_a else ""
    res_a = llm_a.tool_results()

    check(
        "1) Way 1 (Skill): release-audit 스킬 등록 + bash 스크립트 2건 실행 성공",
        proc_a.returncode == 0 and "release-audit" in sys_a and len(res_a) == 2,
        f"rc={proc_a.returncode} res_count={len(res_a)} err={proc_a.stderr[-300:]}",
    )
    a_pass = extract_json(res_a[0])
    a_fail = extract_json(res_a[1])
    check(
        "2) Way 1 (Skill) 판정 정확: v2.4.0-ready=PASS, v2.5.0-broken=FAIL(4항목 모두 실패)",
        a_pass.get("verdict") == "PASS"
        and a_pass.get("failed_checks") == []
        and a_fail.get("verdict") == "FAIL"
        and a_fail.get("failed_checks") == ["version_semver", "changelog_entry", "tests_passed", "no_secrets"],
        f"pass={a_pass} fail={a_fail}",
    )

# 2. Way 2: stdio MCP (.omp/mcp.json -> release_auditor 5개 도구, tools.commands: false 직노출)
with OmpSandbox("omp-33-mcp-direct", config_yml=DIRECT_SCHEMA_CFG) as sb_b:
    toks_b = measure_toks(sb_b, DIR_B, "mcp")
    proc_b, _, llm_b = sb_b.run_scripted(
        [
            ("tool", "mcp__release_auditor_audit_release", {"release": "v2.4.0-ready"}),
            ("tool", "mcp__release_auditor_audit_release", {"release": "v2.5.0-broken"}),
            "MCP-AUDIT-DONE",
        ],
        "release_auditor MCP 서버로 v2.4.0-ready와 v2.5.0-broken을 감사해 줘",
        DIR_B,
    )
    reqs_b = llm_b.main_requests()
    tools_b = llm_b.tool_names(reqs_b[0]) if reqs_b else []
    bytes_b = tools_schema_bytes(reqs_b[0]) if reqs_b else 0
    res_b = llm_b.tool_results()
    mcp_tools_b = [t for t in tools_b if t.startswith("mcp__release_auditor_")]

    check(
        "3) Way 2 (MCP, tools.commands=false): 5개 mcp__release_auditor_* 도구가 req.tools에 직노출되고 감사 성공",
        proc_b.returncode == 0 and len(mcp_tools_b) == 5 and len(res_b) == 2,
        f"rc={proc_b.returncode} mcp_tools={mcp_tools_b} res_count={len(res_b)} err={proc_b.stderr[-300:]}",
    )
    b_pass = extract_json(res_b[0])
    b_fail = extract_json(res_b[1])

# 2b. OMP 19.8.11 기본 모드(tools.commands: true)의 MCP 스키마 절감 효과 실측
with OmpSandbox("omp-33-mcp-default") as sb_b_def:
    proc_b_def, _, llm_b_def = sb_b_def.run_scripted(
        [
            ("tool", "mcp__release_auditor_audit_release", {"release": "v2.4.0-ready"}),
            "MCP-CMD-MODE-DONE",
        ],
        "release_auditor 감사 실행",
        DIR_B,
    )
    reqs_b_def = llm_b_def.main_requests()
    tools_b_def = llm_b_def.tool_names(reqs_b_def[0]) if reqs_b_def else []
    bytes_b_def = tools_schema_bytes(reqs_b_def[0]) if reqs_b_def else 0
    res_b_def = llm_b_def.tool_results()
    b_def_pass = extract_json(res_b_def[0]) if res_b_def else {}

    check(
        "4) OMP 기본 tools.commands=true 최적화: 5개 MCP 도구가 온디맨드 커맨드로 마운트되어 req.tools 크기 대폭 절감",
        proc_b_def.returncode == 0
        and len(tools_b_def) < len(tools_b)
        and bytes_b_def < bytes_b
        and b_def_pass == b_pass,
        f"default=({len(tools_b_def)} tools, {bytes_b_def}B) vs direct=({len(tools_b)} tools, {bytes_b}B)",
    )

# 3. Way 3: TypeScript Extension (.omp/extensions/release-audit.ts, pi.registerTool + pi.typebox)
with OmpSandbox("omp-33-ext", config_yml=DIRECT_SCHEMA_CFG) as sb_c:
    toks_c = measure_toks(sb_c, DIR_C, "ext")
    proc_c, _, llm_c = sb_c.run_scripted(
        [
            ("tool", "release_audit", {"release": "v2.4.0-ready"}),
            ("tool", "release_audit", {"release": "v2.5.0-broken"}),
            "EXT-AUDIT-DONE",
        ],
        "release_audit 확장 도구로 v2.4.0-ready와 v2.5.0-broken을 감사해 줘",
        DIR_C,
    )
    reqs_c = llm_c.main_requests()
    tools_c = llm_c.tool_names(reqs_c[0]) if reqs_c else []
    bytes_c = tools_schema_bytes(reqs_c[0]) if reqs_c else 0
    res_c = llm_c.tool_results()

    check(
        "5) Way 3 (TS Extension): 인프로세스 TypeBox 도구 release_audit가 직노출되고 2건 감사 성공",
        proc_c.returncode == 0 and "release_audit" in tools_c and len(res_c) == 2,
        f"rc={proc_c.returncode} has_tool={'release_audit' in tools_c} err={proc_c.stderr[-300:]}",
    )
    c_pass = extract_json(res_c[0])
    c_fail = extract_json(res_c[1])

# 4. Bonus Way 4: 내장 `eval` Python 셀로 두 릴리스를 1턴 배치 감사 (추가 도구·서브프로세스 0개)
EVAL_CODE = f"""
import importlib.util, json, pathlib
script = pathlib.Path({str(DIR_A / ".omp/skills/release-audit/scripts/release_audit.py")!r})
spec = importlib.util.spec_from_file_location("release_audit", script)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
print(json.dumps({{
    "ready": mod.audit_release("v2.4.0-ready"),
    "broken": mod.audit_release("v2.5.0-broken"),
}}, ensure_ascii=False, indent=2))
""".strip()

with OmpSandbox("omp-33-eval", config_yml=DIRECT_SCHEMA_CFG) as sb_d:
    proc_d, _, llm_d = sb_d.run_scripted(
        [
            ("tool", "eval", {"language": "py", "code": EVAL_CODE, "title": "Batch release audit"}),
            "EVAL-BATCH-DONE",
        ],
        "내장 eval Python 셀로 v2.4.0-ready와 v2.5.0-broken을 한 번에 감사해 줘",
        HERE,
    )
    reqs_d = llm_d.main_requests()
    tools_d = llm_d.tool_names(reqs_d[0]) if reqs_d else []
    bytes_d = tools_schema_bytes(reqs_d[0]) if reqs_d else 0
    res_d = llm_d.tool_results()
    d_bundle = extract_json(res_d[0]) if res_d else {}
    d_pass = d_bundle.get("ready", {})
    d_fail = d_bundle.get("broken", {})

    check(
        "6) 보너스 Way 4 (내장 eval Python 셀): 단일 eval 호출(총 2 LLM 턴)로 두 릴리스 일괄 감사 성공",
        proc_d.returncode == 0
        and len(reqs_d) == 2
        and d_pass.get("verdict") == "PASS"
        and d_fail.get("verdict") == "FAIL",
        f"rc={proc_d.returncode} turns={len(reqs_d)} res={res_d}",
    )

# 5. 결정론 100% 일치 검증 (4방식 모두 키·값 완전 동일)
check(
    "7) 결정론 100% 일치: v2.4.0-ready PASS JSON 페이로드가 4방식(Skill/MCP/Extension/eval) 모두 완전히 동일",
    a_pass == b_pass == c_pass == d_pass,
    f"a={a_pass}\nb={b_pass}\nc={c_pass}\nd={d_pass}",
)
check(
    "8) 결정론 100% 일치: v2.5.0-broken FAIL JSON 페이로드(4개 실패 항목 포함)가 4방식 모두 완전히 동일",
    a_fail == b_fail == c_fail == d_fail,
    f"a={a_fail}\nb={b_fail}\nc={c_fail}\nd={d_fail}",
)

# 6. 직접 스키마(tools.commands=false) 도구 수 및 바이트 크기 순서 검증
check(
    "9) 직노출 도구 수 비교: Skill(기본) < Extension(+1 release_audit) < MCP(+5 mcp__release_auditor_*)",
    len(tools_a) < len(tools_c) < len(tools_b)
    and len(tools_c) - len(tools_a) == 1
    and len(tools_b) - len(tools_a) == 5,
    f"counts: skill={len(tools_a)}, ext={len(tools_c)}, mcp={len(tools_b)}, eval={len(tools_d)}",
)
check(
    "10) 직노출 req.tools JSON 스키마 바이트 비교: Skill < Extension < MCP",
    bytes_a < bytes_c < bytes_b,
    f"bytes: skill={bytes_a}B, ext={bytes_c}B, mcp={bytes_b}B, mcp_default_cmd={bytes_b_def}B",
)

# 7. omp toks --json 시스템 프롬프트 토큰 계측 및 요청 수 확인 (요청 수는 FakeLLM 대본이 정한 값)
check(
    "11) omp toks --json 시스템 프롬프트 계측 성공, 대본대로 요청이 오감(eval 2회, Skill/MCP/Extension 3회)",
    toks_a["o200k"] > 0
    and toks_b["o200k"] > 0
    and toks_c["o200k"] > 0
    and toks_a["bytes"] > toks_c["bytes"]  # Skill 메타데이터가 시스템 프롬프트에 추가됨
    and len(reqs_d) == 2
    and len(reqs_a) == len(reqs_b) == len(reqs_c) == 3,
    f"toks: a={toks_a}, b={toks_b}, c={toks_c} | turns: a={len(reqs_a)}, b={len(reqs_b)}, c={len(reqs_c)}, d={len(reqs_d)}",
)

print(
    "INFO 실측 요약 | "
    f"Way1(Skill): tools={len(tools_a)}, schema={bytes_a}B, sys={toks_a['bytes']}B/{toks_a['o200k']}tok, turns={len(reqs_a)} | "
    f"Way2(MCP direct): tools={len(tools_b)}, schema={bytes_b}B, sys={toks_b['bytes']}B/{toks_b['o200k']}tok, turns={len(reqs_b)} | "
    f"Way2b(MCP default tools.commands=true): tools={len(tools_b_def)}, schema={bytes_b_def}B | "
    f"Way3(Extension): tools={len(tools_c)}, schema={bytes_c}B, sys={toks_c['bytes']}B/{toks_c['o200k']}tok, turns={len(reqs_c)} | "
    f"Way4(eval py): tools={len(tools_d)}, schema={bytes_d}B, turns={len(reqs_d)}",
    flush=True,
)

finish()
