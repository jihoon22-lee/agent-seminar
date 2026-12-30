"""저장 직후 자동 검사기 (Python 표준 라이브러리만 사용) — .py 및 .json 진단.

종료 코드 규약:
  0: 문제 없음 (stdout: "OK")
  1: 수정이 필요한 진단 이슈 발견 (stdout: 줄별 진단 목록)
  2: 사용법 또는 파일 읽기 오류
"""
from __future__ import annotations

import ast
import json
import pathlib
import sys


def check_python(path: pathlib.Path, source: str) -> list[str]:
    issues: list[str] = []
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as exc:
        issues.append(f"{exc.lineno or 1}행: Python 문법 오류: {exc.msg}")
        return issues

    # 1) 최상위 미사용 import 탐지
    imported: list[tuple[str, int]] = []
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.asname or alias.name.split(".")[0]
                imported.append((name, node.lineno))
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    continue
                name = alias.asname or alias.name
                imported.append((name, node.lineno))

    used_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            used_names.add(node.id)
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "breakpoint":
                issues.append(f"{node.lineno}행: 디버그용 breakpoint() 호출이 남아 있습니다. 제거하세요.")

    for name, lineno in imported:
        if name not in used_names and not name.startswith("_"):
            issues.append(f"{lineno}행: 미사용 import '{name}' — 사용하지 않으면 제거하세요.")

    return issues


def check_json(source: str) -> list[str]:
    issues: list[str] = []
    try:
        data = json.loads(source)
    except json.JSONDecodeError as exc:
        issues.append(f"{exc.lineno}행 {exc.colno}열: JSON 문법 오류: {exc.msg}")
        return issues

    if isinstance(data, dict):
        keys = list(data.keys())
        if keys != sorted(keys):
            issues.append(f"키 정렬 권장: 현재 순서 {keys} -> 알파벳 순 {sorted(keys)}")
    return issues


def main() -> int:
    if len(sys.argv) != 2:
        sys.stderr.write("usage: validate_file.py <path>\n")
        return 2
    target = pathlib.Path(sys.argv[1])
    if not target.is_file():
        sys.stderr.write(f"file not found: {target}\n")
        return 2

    source = target.read_text(encoding="utf-8", errors="replace")
    suffix = target.suffix.lower()
    if suffix == ".py":
        issues = check_python(target, source)
    elif suffix == ".json":
        issues = check_json(source)
    else:
        return 0

    if issues:
        print("\n".join(issues))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
