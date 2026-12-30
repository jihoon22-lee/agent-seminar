"""OMP-13 검증: --system-prompt-template 교체 효과 및 기본 프롬프트 대비 문자/토큰 대폭 절감 확인."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import OmpSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
TPL = HERE / "minimal-prompt.md"

with OmpSandbox("omp-13") as sb:
    default_sys = sb.render_system(HERE, ["-p"])
    custom_sys = sb.render_system(HERE, ["-p", "--system-prompt-template", str(TPL)])
    check("커스텀 템플릿 마커([CUSTOM-TEMPLATE-MARKER])가 렌더링에 반영됨",
          "[CUSTOM-TEMPLATE-MARKER]" in custom_sys,
          custom_sys[:300])
    check("커스텀 템플릿 적용 시 시스템 프롬프트 크기가 기본 대비 절반 이하로 축소됨",
          len(custom_sys) < len(default_sys) * 0.5,
          f"custom={len(custom_sys)} chars vs default={len(default_sys)} chars")

    # 실제 실행에서도 커스텀 시스템 프롬프트 + --append-system-prompt 조합이 모델로 전달됨
    proc, _, llm = sb.run_scripted(
        ["SLIM-OK"],
        "감사해줘",
        HERE,
        extra_args=[
            "--system-prompt-template", str(TPL),
            "--append-system-prompt", "[APPENDED-EXTRA-RULE]",
        ],
    )
    check("커스텀 템플릿 + --append-system-prompt 실행 정상 종료", proc.returncode == 0, proc.stderr[-400:])
    sent = llm.all_text()
    check("모델 요청에 템플릿 마커와 추가 지시([APPENDED-EXTRA-RULE])가 모두 포함됨",
          "[CUSTOM-TEMPLATE-MARKER]" in sent and "[APPENDED-EXTRA-RULE]" in sent)

finish()
