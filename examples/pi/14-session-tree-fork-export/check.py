"""PI-14 검증: 영속 JSONL 세션 저장, --fork 분기, --export 단일 HTML 내보내기 확인."""
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with PiSandbox("pi-14") as sb, FakeLLM(["FIRST-ANSWER", "FORKED-ANSWER"]) as llm:
    sb.write_models(llm.pi_models_json())
    sdir = sb.root / "my-sessions"
    sdir.mkdir()

    # 1. 영속 세션 생성 (--no-session 없이 --session-dir 지정)
    p1 = sb.pi([
        "--agent-dir", str(sb.agent_dir),
        "--session-dir", str(sdir),
        "--offline", "--no-approve",
        "-p", "--model", "fake/echo",
        "--name", "seminar-tree-demo",
        "첫 번째 질문입니다",
    ], HERE)
    check("1차 영속 세션 실행 정상 종료", p1.returncode == 0, p1.stderr[-400:])
    jsonl_files = sorted(sdir.rglob("*.jsonl"))
    check("JSONL 세션 파일 1개 생성됨", len(jsonl_files) == 1, str(jsonl_files))
    orig = jsonl_files[0]
    orig_lines = orig.read_text(encoding="utf-8").splitlines()
    check("세션 파일이 id/parentId 트리 엔트리 JSONL 형식임",
          any('"parentId"' in l for l in orig_lines) and any("FIRST-ANSWER" in l for l in orig_lines))

    # 2. --fork로 원본 세션을 보존한 채 새 파일로 분기
    p2 = sb.pi([
        "--agent-dir", str(sb.agent_dir),
        "--session-dir", str(sdir),
        "--offline", "--no-approve",
        "--fork", str(orig),
        "-p", "--model", "fake/echo",
        "분기 후 두 번째 질문입니다",
    ], HERE)
    check("--fork 분기 실행 정상 종료", p2.returncode == 0, p2.stderr[-400:])
    jsonl_after = sorted(sdir.rglob("*.jsonl"))
    check("--fork 후 새 세션 파일이 추가됨(총 2개) 및 원본 파일 내용 보존",
          len(jsonl_after) == 2 and orig.read_text(encoding="utf-8").splitlines() == orig_lines,
          f"count={len(jsonl_after)}")
    forked = next(f for f in jsonl_after if f != orig)
    forked_text = forked.read_text(encoding="utf-8")
    check("분기 세션에 이전 대화(FIRST-ANSWER)와 새 대화(FORKED-ANSWER)가 모두 포함",
          "FIRST-ANSWER" in forked_text and "FORKED-ANSWER" in forked_text)

    # 3. --export로 단일 HTML 리포트 내보내기 (세션 데이터는 HTML 내 base64 페이로드로 내장)
    out_html = sb.root / "exported-session.html"
    p3 = sb.pi(["--export", str(forked), str(out_html)], HERE)
    check("pi --export HTML 내보내기 정상 종료", p3.returncode == 0, p3.stderr[-400:])
    html_text = out_html.read_text(encoding="utf-8") if out_html.exists() else ""
    import base64, re
    has_payload = "FORKED-ANSWER" in html_text
    if not has_payload:
        for b64 in re.findall(r'[A-Za-z0-9+/]{80,}={0,2}', html_text):
            try:
                dec = base64.b64decode(b64).decode("utf-8", errors="ignore")
                if "FORKED-ANSWER" in dec:
                    has_payload = True
                    break
            except Exception:
                pass
    check("내보낸 단일 HTML(자체 완결 뷰어)에 분기 대화(FORKED-ANSWER)가 내장됨",
          out_html.exists() and "<html" in html_text.lower() and has_payload,
          f"exists={out_html.exists()}, size={len(html_text)}, has_payload={has_payload}")

finish()
