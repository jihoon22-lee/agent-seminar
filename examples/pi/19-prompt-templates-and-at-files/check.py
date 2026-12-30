"""PI-19 검증: 고급 프롬프트 템플릿(위치/기본값/슬라이스/하위폴더), @file 첨부, --no-prompt-templates/--prompt-template, pi.registerFlag/getFlag."""
import json
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from harness_test import PiSandbox, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def sys_and_user(llm) -> tuple[str, str]:
    reqs = llm.main_requests()
    if not reqs:
        return "", ""
    sys_parts, user_parts = [], []
    for m in reqs[0].get("messages", []):
        role = m.get("role")
        txt = llm.message_text(m)
        if role in ("system", "developer"):
            sys_parts.append(txt)
        elif role == "user":
            user_parts.append(txt)
    return "\n".join(sys_parts), "\n".join(user_parts)


with PiSandbox("pi-19") as sb:
    # 1. 기본값 치환: 인자 없이 /release-check 호출
    p1, _, llm1 = sb.run_scripted(["OK"], "/release-check", HERE, approve=True)
    _, user1 = sys_and_user(llm1)
    check(
        "1) /release-check 인자 생략 시 ${1:-core-api}, ${2:-staging}, ${@:-none} 기본값 확장",
        p1.returncode == 0
        and "[RELEASE-TEMPLATE-PI19]" in user1
        and "대상 서비스: core-api" in user1
        and "배포 환경: staging" in user1
        and "전체 인자: none" in user1,
        user1[:400],
    )

    # 2. 따옴표 인자 + 이스케이프 + 슬라이스(${@:2:2}) + 나머지(${@:3})
    p2, _, llm2 = sb.run_scripted(
        ["OK"],
        r'/release-check "payment \"v2\" api" prod latency security rollback',
        HERE,
        approve=True,
    )
    _, user2 = sys_and_user(llm2)
    check(
        "2) 따옴표·이스케이프 인자($1), 범위 슬라이스(${@:2:2}='prod latency'), 나머지(${@:3}) 정확 치환",
        p2.returncode == 0
        and '대상 서비스: payment "v2" api' in user2
        and "배포 환경: prod" in user2
        and "앞 2개 보조 인자: prod latency" in user2
        and "나머지 점검 항목: latency security rollback" in user2,
        user2[:500],
    )

    # 3. 하위 폴더 템플릿(.pi/prompts/security/incident.md):
    #    a) settings.prompts가 없는 일반 디렉터리에서는 자동 발견되지 않음을 sb.root 임시 복제본으로 증명
    no_cfg_proj = sb.root / "nested-without-settings"
    (no_cfg_proj / ".pi" / "prompts" / "security").mkdir(parents=True)
    (no_cfg_proj / ".pi" / "prompts" / "security" / "incident.md").write_text(
        (HERE / ".pi/prompts/security/incident.md").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    p3a, _, llm3a = sb.run_scripted(["OK"], "/incident P1 auth-leak", no_cfg_proj, approve=True)
    _, user3a = sys_and_user(llm3a)
    #    b) .pi/settings.json에 "prompts": ["prompts/security"]가 있는 HERE에서는 /incident로 정상 확장!
    p3b, _, llm3b = sb.run_scripted(["OK"], "/incident P1 auth-leak token-leak", HERE, approve=True)
    _, user3b = sys_and_user(llm3b)
    check(
        "3) 중첩 하위 폴더(.pi/prompts/security/incident.md)는 기본 미발견, settings.prompts 등록 시 /incident로 확장",
        p3a.returncode == 0
        and p3b.returncode == 0
        and "[NESTED-INCIDENT-PI19]" not in user3a
        and "/incident P1 auth-leak" in user3a
        and "[NESTED-INCIDENT-PI19]" in user3b
        and "심각도: P1" in user3b
        and "사건 요약: auth-leak token-leak" in user3b,
        f"without={user3a[:120]} with={user3b[:250]}",
    )

    # 4. --no-prompt-templates (-np) 비활성화 vs --no-prompt-templates --prompt-template <외부 파일> 선택 로드
    _, _, llm4a = sb.run_scripted(
        ["OK"], "/release-check", HERE, approve=True, extra_args=["--no-prompt-templates"]
    )
    _, user4a = sys_and_user(llm4a)
    _, _, llm4b = sb.run_scripted(
        ["OK"],
        "/hotfix INC-404 결제 타임아웃 긴급 패치",
        HERE,
        approve=True,
        extra_args=["--no-prompt-templates", "--prompt-template", str(HERE / "extra-prompts/hotfix.md")],
    )
    _, user4b = sys_and_user(llm4b)
    check(
        "4) --no-prompt-templates는 .pi/prompts 비활성화, --prompt-template 명시 경로(/hotfix)는 선택 로드",
        "[RELEASE-TEMPLATE-PI19]" not in user4a
        and "/release-check" in user4a
        and "[EXTERNAL-HOTFIX-PI19]" in user4b
        and "티켓: INC-404" in user4b
        and "사유: 결제 타임아웃 긴급 패치" in user4b,
        f"np={user4a[:120]} explicit={user4b[:250]}",
    )

    # 5. CLI @file 복수 첨부 주입 확인 (<file name="...">...</file>)
    p5, _, llm5 = sb.run_scripted(
        ["OK"],
        "첨부된 명세와 메트릭을 교차 검토해줘",
        HERE,
        approve=True,
        extra_args=["@attachments/spec.md", "@attachments/metrics.json"],
    )
    _, user5 = sys_and_user(llm5)
    check(
        "5) CLI @file 복수 인자(@attachments/spec.md, @attachments/metrics.json)가 <file> 블록으로 첫 사용자 프롬프트에 주입됨",
        p5.returncode == 0
        and "<file name=" in user5
        and "[SPEC-ATTACHMENT-PI19]" in user5
        and "METRICS-ATTACHMENT-PI19" in user5
        and "첨부된 명세와 메트릭을 교차 검토해줘" in user5,
        user5[:500],
    )

    # 6. 중요 엣지 케이스: @file을 슬래시 템플릿과 같은 첫 프롬프트에 넘기면 <file> 접두어가 붙어 /템플릿이 확장되지 않음
    p6, _, llm6 = sb.run_scripted(
        ["OK"],
        "/release-check billing prod",
        HERE,
        approve=True,
        extra_args=["@attachments/spec.md"],
    )
    _, user6 = sys_and_user(llm6)
    check(
        "6) [엣지 케이스] @file + /release-check 동시 전달 시 <file> 블록이 선행해 템플릿 확장이 일어나지 않음",
        p6.returncode == 0
        and "[SPEC-ATTACHMENT-PI19]" in user6
        and "[RELEASE-TEMPLATE-PI19]" not in user6
        and "/release-check billing prod" in user6,
        user6[:400],
    )

    # 7. pi.registerFlag()로 등록한 플래그가 pi --help에 자동 표시됨
    help_proc = sb.pi(["--agent-dir", str(sb.agent_dir), "--offline", "--approve", "--help"], HERE)
    check(
        "7) pi.registerFlag로 등록한 --profile 및 --strict-audit이 pi --help 출력에 자동 포함됨",
        help_proc.returncode == 0 and "--profile" in help_proc.stdout and "--strict-audit" in help_proc.stdout,
        help_proc.stdout[-400:],
    )

    # 8. 기본값 상태의 pi.getFlag() 조회 확인
    p8, _, llm8 = sb.run_scripted(["OK"], "flag defaults", HERE, approve=True)
    sys8, _ = sys_and_user(llm8)
    check(
        "8) 커스텀 플래그 미지정 시 pi.getFlag()가 기본값(profile=standard, strict=false) 반환",
        p8.returncode == 0 and "[CUSTOM-FLAGS-PI19] profile=standard strict=false" in sys8,
        sys8[-400:],
    )

    # 9. 커스텀 string + boolean 플래그 전달 (--profile release --strict-audit -- <prompt> 및 =true 형식)
    p9a, _, llm9a = sb.run_scripted(
        ["OK"],
        "flag override with separator",
        HERE,
        approve=True,
        extra_args=["--profile", "release", "--strict-audit", "--"],
    )
    sys9a, _ = sys_and_user(llm9a)
    p9b, _, llm9b = sb.run_scripted(
        ["OK"],
        "flag override with equals",
        HERE,
        approve=True,
        extra_args=["--profile=incident", "--strict-audit=true"],
    )
    sys9b, _ = sys_and_user(llm9b)
    check(
        "9) 커스텀 플래그 전달(--profile release --strict-audit -- 및 --profile=incident --strict-audit=true)이 getFlag()에 반영",
        p9a.returncode == 0
        and "[CUSTOM-FLAGS-PI19] profile=release strict=true factory_seen=standard" in sys9a
        and p9b.returncode == 0
        and "[CUSTOM-FLAGS-PI19] profile=incident strict=true factory_seen=standard" in sys9b,
        f"a={sys9a[-200:]} b={sys9b[-200:]}",
    )

    # 10. [실전 함정 검증] boolean 확장 플래그 바로 뒤에 구분자(--) 없이 프롬프트를 두면
    #     1차 CLI 파서가 프롬프트를 플래그 값으로 소비해 LLM 요청이 0건으로 종료됨
    p10, _, llm10 = sb.run_scripted(
        ["OK"],
        "swallowed prompt without separator",
        HERE,
        approve=True,
        extra_args=["--strict-audit"],
    )
    check(
        "10) [실전 함정 확인] --strict-audit 뒤에 '--'나 '=true' 없이 바로 프롬프트를 두면 프롬프트가 플래그 값으로 소비됨(요청 0건)",
        p10.returncode == 0 and len(llm10.main_requests()) == 0,
        f"rc={p10.returncode} reqs={len(llm10.main_requests())}",
    )

finish()
