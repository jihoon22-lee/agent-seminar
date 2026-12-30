"""PI-06 검증: QuickJS codemode 샌드박스에서 MCP 필터링 + store()/load() 상태 유지 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

SCRIPT_1 = """
const res = await tools.mcp__catalog__list_all({});
const items = JSON.parse(res.content[0].text);
const critical = items.filter((x) => x.tier === "critical").map((x) => x.id);
store("critical_ids", critical);
return { total: items.length, criticalCount: critical.length, critical };
""".strip()

SCRIPT_2 = """
const saved = load("critical_ids");
const first = await tools.mcp__catalog__get_item({ id: saved[0] });
return { fromStore: saved.length, detail: JSON.parse(first.content[0].text) };
""".strip()

with PiSandbox("pi-06") as sb:
    proc, _, llm = sb.run_scripted(
        [
            ("tool", "codemode", {"code": SCRIPT_1}),
            ("tool", "codemode", {"code": SCRIPT_2}),
            "CODEMODE-DONE",
        ],
        "critical 서비스만 추려줘",
        HERE,
        approve=True,
    )
    check("codemode 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    results = llm.tool_results()
    check("1차 스크립트: 50개 중 critical 5개만 필터링되어 반환됨",
          any('"total":50' in r.replace(" ", "") and '"criticalCount":5' in r.replace(" ", "") for r in results),
          str(results)[:600])
    check("원문 50개 중 비-critical 항목(SVC-001)은 모델 컨텍스트에 유입되지 않음",
          all("SVC-001" not in r for r in results))
    check("2차 스크립트: store()/load()로 이전 턴 상태(5건)를 이어 받아 SVC-010 상세 조회",
          any('"fromStore":5' in r.replace(" ", "") and "SVC-010" in r for r in results),
          str(results)[-600:])

finish()
