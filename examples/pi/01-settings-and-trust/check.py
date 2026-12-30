"""PI-01 검증: settings.json defaultTools (+/-) 병합과 --approve / --no-approve 신뢰 경계 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent

with PiSandbox("pi-01") as sb:
    # 1. --approve: .pi/settings.json 적용 (-bash, +grep, +find)
    proc1, events1, llm1 = sb.run_scripted(["TRUSTED-OK"], "hi", HERE, approve=True)
    check("--approve 실행 정상 종료", proc1.returncode == 0, proc1.stderr[-400:])
    tools_trusted = llm1.tool_names(llm1.main_requests()[0]) if llm1.main_requests() else []
    check("--approve 시 bash 제외되고 grep, find 추가됨",
          tools_trusted == ["edit", "find", "grep", "read", "write"],
          str(tools_trusted))

    # 2. --no-approve: .pi/settings.json 무시 -> Pi 기본 도구 4개
    proc2, events2, llm2 = sb.run_scripted(["UNTRUSTED-OK"], "hi", HERE, approve=False)
    check("--no-approve 실행 정상 종료", proc2.returncode == 0, proc2.stderr[-400:])
    tools_untrusted = llm2.tool_names(llm2.main_requests()[0]) if llm2.main_requests() else []
    check("--no-approve 시 프로젝트 설정 무시되고 기본 4개 도구(bash, edit, read, write)만 노출",
          tools_untrusted == ["bash", "edit", "read", "write"],
          str(tools_untrusted))

    # 3. CLI --tools 플래그로 1회성 읽기 전용 제한
    proc3, events3, llm3 = sb.run_scripted(["RO-OK"], "hi", HERE, approve=True, extra_args=["--tools", "read,grep"])
    tools_ro = llm3.tool_names(llm3.main_requests()[0]) if llm3.main_requests() else []
    check("--tools read,grep 플래그가 settings.json을 1회성으로 덮어씀",
          tools_ro == ["grep", "read"],
          str(tools_ro))

finish()
