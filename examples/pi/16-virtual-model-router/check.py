"""PI-16 검증: pi.registerVirtualModel 기반 의도/thinkingLevel/상태(phase) 동적 라우팅과 FakeLLM body['model'] 실측."""
import json
import pathlib
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import PiSandbox, _parse_jsonl, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def two_tier_models_json(base_url: str, *, include_deep: bool = True) -> dict:
    models = [
        {
            "id": "fast",
            "name": "Fast Tier",
            "contextWindow": 128000,
            "maxTokens": 8192,
            "cost": {"input": 0.25, "output": 1.0, "cacheRead": 0.03, "cacheWrite": 0.25},
        }
    ]
    if include_deep:
        models.append(
            {
                "id": "deep",
                "name": "Deep Tier",
                "contextWindow": 128000,
                "maxTokens": 8192,
                "cost": {"input": 3.0, "output": 15.0, "cacheRead": 0.3, "cacheWrite": 3.75},
            }
        )
    return {
        "providers": {
            "fake": {
                "baseUrl": base_url,
                "apiKey": "demo-key",
                "api": "openai-completions",
                "models": models,
            }
        }
    }


def run_virtual(
    sb: PiSandbox,
    model_arg: str,
    prompt: str,
    script: list,
    *,
    include_deep: bool = True,
    session_args: list[str] | None = None,
):
    with FakeLLM(script=script) as llm:
        sb.write_models(two_tier_models_json(llm.base_url, include_deep=include_deep))
        args = [
            "--agent-dir", str(sb.agent_dir),
            "--session-dir", str(sb.session_dir),
            "--offline",
            "--approve",
            "-p",
            "--mode", "json",
            "--model", model_arg,
            *(session_args or ["--no-session"]),
            prompt,
        ]
        proc = sb.pi(args, HERE)
        return proc, _parse_jsonl(proc.stdout), llm


with PiSandbox("pi-16") as sb:
    # 1. --list-models router 로 가상 모델 2종 등록 확인
    with FakeLLM(script=[]) as llm0:
        sb.write_models(two_tier_models_json(llm0.base_url))
        listed = sb.pi(["--agent-dir", str(sb.agent_dir), "--offline", "--approve", "--list-models", "router"], HERE)
    check(
        "1) pi --list-models router 에 router/smart 및 router/phased 가상 모델이 노출됨",
        listed.returncode == 0 and "smart" in listed.stdout and "phased" in listed.stdout,
        listed.stdout + listed.stderr,
    )

    # 2. 경량 프롬프트 -> fake/fast 라우팅
    p_fast, ev_fast, llm_fast = run_virtual(sb, "router/smart", "README 오타 한 줄만 확인해줘", ["FAST-OK"])
    fast_models = [r.get("model") for r in llm_fast.main_requests()]
    check(
        "2) 경량 프롬프트는 router/smart -> body['model'] == 'fast'로 라우팅됨",
        p_fast.returncode == 0 and fast_models == ["fast"],
        f"rc={p_fast.returncode} models={fast_models} err={p_fast.stderr[:300]}",
    )

    # 3. 아키텍처/보안 프롬프트 -> fake/deep 라우팅
    p_deep, ev_deep, llm_deep = run_virtual(
        sb, "router/smart", "결제 서비스 멀티 리전 아키텍처 설계와 보안 경계를 분석해줘", ["DEEP-OK"]
    )
    deep_models = [r.get("model") for r in llm_deep.main_requests()]
    check(
        "3) 아키텍처/보안 프롬프트는 router/smart -> body['model'] == 'deep'로 라우팅됨",
        p_deep.returncode == 0 and deep_models == ["deep"],
        f"rc={p_deep.returncode} models={deep_models} err={p_deep.stderr[:300]}",
    )

    # 4. 가상 thinkingLevel(:high / :low) 강제 오버라이드 확인
    p_hi, _, llm_hi = run_virtual(sb, "router/smart:high", "간단히 인사해줘", ["HIGH-OK"])
    hi_models = [r.get("model") for r in llm_hi.main_requests()]
    p_lo, _, llm_lo = run_virtual(sb, "router/smart:low", "아키텍처 보안 설계를 검토해줘", ["LOW-OK"])
    lo_models = [r.get("model") for r in llm_lo.main_requests()]
    check(
        "4) 가상 모델 thinking level(:high -> 강제 deep, :low -> 강제 fast)이 의도 분기를 오버라이드함",
        p_hi.returncode == 0 and hi_models == ["deep"] and p_lo.returncode == 0 and lo_models == ["fast"],
        f"hi={hi_models} lo={lo_models}",
    )

    # 5. Sticky continuation: deep 프롬프트가 read 도구를 호출해도 후속 continuation 요청이 deep 유지
    p_sticky, _, llm_sticky = run_virtual(
        sb,
        "router/smart",
        "sample-service.ts 보안 및 아키텍처 설정을 검토해줘",
        [("tool", "read", {"path": str(HERE / "sample-service.ts")}), "STICKY-DONE"],
    )
    sticky_models = [r.get("model") for r in llm_sticky.main_requests()]
    check(
        "5) 도구 후속 호출(continuation)은 직전 물리 모델(deep)을 sticky 유지해 프롬프트 캐시 보존",
        p_sticky.returncode == 0
        and sticky_models == ["deep", "deep"]
        and any("ap-northeast-2" in r for r in llm_sticky.tool_results()),
        f"rc={p_sticky.returncode} models={sticky_models}",
    )

    # 6. Selection(router/smart) vs Dispatch(fake/deep) 분리 기록 검증 (영속 세션 JSONL 검사)
    p_sess, ev_sess, llm_sess = run_virtual(
        sb,
        "router/smart",
        "데이터베이스 마이그레이션 전략을 설계해줘",
        ["MIGRATION-PLAN"],
        session_args=["--session-id", "pi16-selection-check"],
    )
    session_files = list(sb.session_dir.rglob("*.jsonl"))
    entries = [json.loads(line) for f in session_files for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
    has_virtual_sel = any(
        e.get("type") == "model_change" and e.get("provider") == "router" and e.get("modelId") == "smart"
        for e in entries
    )
    has_physical_disp = any(
        e.get("type") == "message"
        and e.get("message", {}).get("role") == "assistant"
        and e.get("message", {}).get("provider") == "fake"
        and e.get("message", {}).get("model") == "deep"
        for e in entries
    )
    has_router_state_entry = any(
        e.get("type") == "custom"
        and e.get("customType") == "pi.virtual-model-state"
        and e.get("data", {}).get("provider") == "router"
        and e.get("data", {}).get("modelId") == "smart"
        for e in entries
    )
    check(
        "6) 세션 JSONL에 선택(model_change=router/smart), 상태(pi.virtual-model-state), 실행(assistant=fake/deep)이 분리 기록됨",
        p_sess.returncode == 0 and has_virtual_sel and has_physical_disp and has_router_state_entry,
        f"sel={has_virtual_sel} disp={has_physical_disp} state={has_router_state_entry} files={len(session_files)}",
    )

    # 7. 상태 기반 단계 전환(router/phased): Turn 1 planning(deep) -> write 성공 -> continuation에서 implementation(fast) 전환
    target_out = sb.root / "phased-output.txt"
    p_ph1, _, llm_ph1 = run_virtual(
        sb,
        "router/phased",
        "새 설정 파일을 설계하고 작성해줘",
        [("tool", "write", {"path": str(target_out), "content": "generated-by-phase-1\n"}), "PHASE1-DONE"],
        session_args=["--session-id", "pi16-phased-session"],
    )
    ph1_models = [r.get("model") for r in llm_ph1.main_requests()]
    check(
        "7) router/phased: planning(deep)에서 첫 write 성공 직후 continuation이 implementation(fast)으로 자동 전환",
        p_ph1.returncode == 0 and ph1_models == ["deep", "fast"] and target_out.exists(),
        f"rc={p_ph1.returncode} models={ph1_models} exists={target_out.exists()}",
    )

    # 8. 세션 재개(--session-id 재사용) 시 request.state(phase='implementation')가 유지되어 곧바로 fast 호출
    p_ph2, _, llm_ph2 = run_virtual(
        sb,
        "router/phased",
        "이제 남은 주석과 포맷을 마무리해줘",
        ["PHASE2-DONE"],
        session_args=["--session-id", "pi16-phased-session"],
    )
    ph2_models = [r.get("model") for r in llm_ph2.main_requests()]
    check(
        "8) 동일 세션 재개 시 저장된 router state(phase=implementation)가 복원되어 곧바로 fast로 라우팅됨",
        p_ph2.returncode == 0 and ph2_models == ["fast"],
        f"rc={p_ph2.returncode} models={ph2_models} err={p_ph2.stderr[:300]}",
    )

    # 9. 음성 케이스: models.json에 fake/deep이 없는 상태에서 deep 프롬프트 요청 -> 오류 응답(fast로 조용히 폴백하지 않음)
    p_err, ev_err, llm_err = run_virtual(
        sb,
        "router/smart",
        "보안 위협 모델과 아키텍처 설계를 검토해줘",
        ["SHOULD-NOT-RUN"],
        include_deep=False,
    )
    err_blob = p_err.stdout + "\n" + p_err.stderr
    check(
        "9) route()가 대상 물리 모델(fake/deep)을 찾지 못하면 fast로 오라우팅하지 않고 오류로 처리함",
        len(llm_err.main_requests()) == 0 and ("fake/deep" in err_blob or "error" in err_blob.lower()),
        f"reqs={len(llm_err.main_requests())} out={err_blob[:400]}",
    )

finish()
