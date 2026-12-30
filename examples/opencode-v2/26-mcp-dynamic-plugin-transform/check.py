"""V2-26 검증: ctx.mcp.transform(reg.set/update/remove) 동적 MCP 등록·변형 및 ctx.mcp.list() 상태 확인."""
from __future__ import annotations

import json
import pathlib
import shutil
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
LOGS = HERE / "logs"


def read_jsonl(path: pathlib.Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


shutil.rmtree(LOGS, ignore_errors=True)

try:
    with OpenCodeV2Sandbox("v2-26") as sb:
        # 1. 긍정 케이스: service-manifest.json이 존재하는 워크스페이스
        #    - reg.set으로 dyn_workspace 동적 등록
        #    - reg.update로 static_info 환경변수 보강
        #    - reg.remove로 legacy_stub 제거
        proc, _, llm = sb.run_scripted(
            [
                (
                    "tool",
                    "execute",
                    {
                        "code": (
                            "const dyn = await tools.dyn_workspace.describe_runtime({}); "
                            "const st = await tools.static_info.describe_runtime({}); "
                            "return { dyn: JSON.parse(dyn), st: JSON.parse(st) };"
                        )
                    },
                ),
                ("tool", "execute", {"code": "return await tools.legacy_stub.ping({});"}),
                "DONE-WITH-MANIFEST",
            ],
            "동적 등록된 MCP 서버와 변형된 정적 MCP 서버를 조회해줘",
            HERE,
        )
        check("매니페스트가 있는 워크스페이스에서 opencode run 정상 종료", proc.returncode == 0, proc.stderr[-400:])
        results = llm.tool_results()

        check(
            "reg.set으로 동적 등록된 dyn_workspace가 Code Mode에서 호출되어 orders-api/ap-northeast-2 반환",
            any(
                "orders-api" in r
                and "ap-northeast-2" in r
                and "dynamic-from-plugin" in r
                and "registered-via-reg-set" in r
                for r in results
            ),
            str(results)[:600],
        )
        check(
            "reg.update로 변형된 static_info가 기존 역할(static-from-config)과 주입 태그(mutated-via-reg-update)를 모두 유지",
            any("static-from-config" in r and "mutated-via-reg-update" in r for r in results),
            str(results)[:600],
        )
        check(
            "reg.remove로 제거된 legacy_stub 호출 시 Unknown tool로 차단됨",
            any("Unknown tool" in r and "legacy_stub" in r for r in results),
            str(results)[:600],
        )

        records = read_jsonl(LOGS / "mcp-transform.jsonl")
        tx = next((r for r in records if r.get("kind") == "mcp.transform"), {})
        ml = next((r for r in records if r.get("kind") == "mcp.list"), {})
        check(
            "transform 로그에 변환 전(static_info, legacy_stub) -> 변환 후(static_info, dyn_workspace) 기록됨",
            tx.get("manifestFound") is True
            and set(tx.get("beforeServers", [])) == {"static_info", "legacy_stub"}
            and set(tx.get("afterServers", [])) == {"static_info", "dyn_workspace"},
            str(tx),
        )
        listed = {s["name"]: s["status"] for s in ml.get("servers", [])}
        check(
            "ctx.mcp.list()에 dyn_workspace와 static_info가 connected로 조회되고 legacy_stub는 제외됨",
            listed.get("dyn_workspace") == "connected"
            and listed.get("static_info") == "connected"
            and "legacy_stub" not in listed,
            str(ml),
        )

        # 2. 조건부/부정 케이스: service-manifest.json이 없는 워크스페이스 복사본
        no_manifest_dir = pathlib.Path(tempfile.mkdtemp(prefix="v2-26-no-manifest-"))
        try:
            shutil.copy2(HERE / "opencode.jsonc", no_manifest_dir / "opencode.jsonc")
            shutil.copy2(HERE / "mcp_server.py", no_manifest_dir / "mcp_server.py")
            shutil.copytree(HERE / ".opencode", no_manifest_dir / ".opencode")

            proc2, _, llm2 = sb.run_scripted(
                [
                    ("tool", "execute", {"code": "return await tools.static_info.describe_runtime({});"}),
                    ("tool", "execute", {"code": "return await tools.dyn_workspace.describe_runtime({});"}),
                    "DONE-NO-MANIFEST",
                ],
                "매니페스트 없는 워크스페이스에서 MCP 서버 확인",
                no_manifest_dir,
            )
            check("매니페스트 없는 워크스페이스에서도 opencode run 정상 종료", proc2.returncode == 0, proc2.stderr[-400:])
            res2 = llm2.tool_results()
            check(
                "매니페스트 없을 때 static_info는 reg.update 적용 상태로 동작하고 dyn_workspace는 미등록(Unknown tool)",
                any("mutated-via-reg-update" in r for r in res2)
                and any("Unknown tool" in r and "dyn_workspace" in r for r in res2),
                str(res2)[:600],
            )
            recs2 = read_jsonl(no_manifest_dir / "logs" / "mcp-transform.jsonl")
            ml2 = next((r for r in recs2 if r.get("kind") == "mcp.list"), {})
            listed2 = {s["name"]: s["status"] for s in ml2.get("servers", [])}
            check(
                "매니페스트 없을 때 ctx.mcp.list()에는 static_info만 connected이고 dyn_workspace/legacy_stub는 없음",
                listed2 == {"static_info": "connected"},
                str(ml2),
            )
        finally:
            shutil.rmtree(no_manifest_dir, ignore_errors=True)
finally:
    shutil.rmtree(LOGS, ignore_errors=True)

finish()
