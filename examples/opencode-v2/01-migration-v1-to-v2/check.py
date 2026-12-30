"""V2-01 검증: v1 형식과 v2 형식 설정이 opencode v2.6.7에서 어떻게 정규화되는지 확인한다."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OpenCodeV2Sandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def doc_info(sources: list[dict], filename: str) -> dict:
    for src in sources:
        if src.get("type") == "document" and str(src.get("path", "")).endswith(filename):
            return src.get("info", {})
    return {}


with OpenCodeV2Sandbox("v2-01") as sb:
    v1_sources = sb.debug_config(HERE / "v1-style")
    v1_info = doc_info(v1_sources, "opencode.json")
    v1_perms = v1_info.get("permissions", [])
    check("v1 permission.bash -> v2 permissions[{action:'shell', ...}] 자동 변환",
          any(p.get("action") == "shell" and p.get("resource") == "git status*" and p.get("effect") == "allow" for p in v1_perms),
          str(v1_perms))
    check("v1 mcp.glossary -> v2 mcp.servers.glossary 자동 변환",
          "glossary" in v1_info.get("mcp", {}).get("servers", {}),
          str(v1_info.get("mcp")))

    v2_sources = sb.debug_config(HERE / "v2-style")
    v2_info = doc_info(v2_sources, "opencode.jsonc")
    check("v2 opencode.jsonc 주석 포함 파일 정상 파싱", bool(v2_info), str(v2_sources))
    check("v2 permissions 배열과 v1 정규화 결과가 동일",
          v1_info.get("permissions") == v2_info.get("permissions"),
          f"v1={v1_info.get('permissions')} vs v2={v2_info.get('permissions')}")
    check("v2 mcp.servers.glossary 유지",
          v2_info.get("mcp", {}).get("servers", {}).get("glossary", {}).get("type") == "local",
          str(v2_info.get("mcp")))

finish()
