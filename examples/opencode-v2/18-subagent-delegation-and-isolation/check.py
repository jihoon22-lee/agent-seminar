"""V2-18 검증: v2 비동기 subagent 위임, 커스텀 서브에이전트(auditor) 권한 격리 및 <background-result> 수신 확인."""
import json
import pathlib
import shutil
import sys
import threading

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import OpenCodeV2Sandbox, _parse_jsonl, check, finish  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


class SubagentRoutingFakeLLM(FakeLLM):
    """부모 세션과 자식(auditor) 세션을 시스템 프롬프트로 구분해 결정적으로 응답하는 FakeLLM."""

    def __init__(self, target_file: pathlib.Path, forbidden_write: pathlib.Path):
        super().__init__()
        self.target_file = target_file
        self.forbidden_write = forbidden_write
        self._route_lock = threading.Lock()
        self.parent_reqs: list[dict] = []
        self.child_reqs: list[dict] = []

    def _send(self, handler, body, reply):
        if not body.get("tools"):
            super()._send(handler, body, "AUX")
            return

        msgs = body.get("messages", [])
        sys_text = "\n".join(self.message_text(m) for m in msgs if m.get("role") == "system")
        is_child = "보안·설정 감사 서브에이전트(`auditor`)" in sys_text
        all_msg_text = "\n".join(self.message_text(m) for m in msgs)

        with self._route_lock:
            if is_child:
                idx = len(self.child_reqs)
                self.child_reqs.append(body)
                if idx == 0:
                    # 격리 검증 1: deny된 shell 도구 호출 강제 시도
                    next_reply = ("tool", "shell", {"command": "echo SHOULD-NOT-RUN", "description": "blocked shell"})
                elif idx == 1:
                    # 격리 검증 2: deny된 write 도구 호출 강제 시도
                    next_reply = ("tool", "write", {"path": str(self.forbidden_write), "content": "unauthorized"})
                elif idx == 2:
                    # 허용된 read 도구로 감사 대상 파일 읽기
                    next_reply = ("tool", "read", {"path": str(self.target_file)})
                else:
                    next_reply = "AUDITOR-REPORT-OK: tls_verify=false, allow_anonymous=true, debug_mode=true 발견"
            else:
                idx = len(self.parent_reqs)
                self.parent_reqs.append(body)
                has_completion = '<background-result kind="subagent" sessionID=' in all_msg_text
                if idx == 0:
                    next_reply = (
                        "tool",
                        "subagent",
                        {
                            "agent": "auditor",
                            "description": "Audit production config",
                            "prompt": f"{self.target_file} 파일을 감사하고 보안 위험을 보고해줘.",
                        },
                    )
                elif not has_completion:
                    # v2 subagent는 비동기 백그라운드 실행이므로 부모는 일단 응답을 마치고 완료 통지를 기다린다.
                    next_reply = "auditor 서브에이전트에 감사를 위임했습니다. 완료 결과를 기다립니다."
                else:
                    next_reply = "PARENT-SUMMARY-OK: auditor 감사 결과(tls_verify=false 등 3건)를 수신했습니다."

        super()._send(handler, body, next_reply)


with OpenCodeV2Sandbox("v2-18") as sb:
    # 1. debug agents에 auditor가 mode=subagent 및 write/edit/shell deny로 등록됨
    agents = sb.debug_agents(HERE)
    auditor = next((a for a in agents if a.get("id") == "auditor"), None)
    aud_perms = auditor.get("permissions", []) if auditor else []
    check(
        "1) debug agents에 커스텀 에이전트 auditor가 mode='subagent'와 write/edit/shell deny로 등록됨",
        auditor is not None
        and auditor.get("mode") == "subagent"
        and all(
            any(p.get("action") == act and p.get("effect") == "deny" for p in aud_perms)
            for act in ("write", "edit", "shell")
        ),
        f"auditor={auditor}",
    )

    # 임시 워크스페이스에 복사해 실행(저장소 무오염 보장)
    work = sb.root / "work"
    shutil.copytree(HERE / ".opencode", work / ".opencode")
    shutil.copytree(HERE / "sample", work / "sample")
    target_yaml = work / "sample" / "config-audit.yaml"
    forbidden_txt = work / "should-never-exist.txt"

    with SubagentRoutingFakeLLM(target_yaml, forbidden_txt) as llm:
        env = {"OPENCODE_CONFIG_CONTENT": json.dumps(llm.opencode_provider_config())}
        proc = sb.opencode(
            ["run", "-m", "fake/echo", "--format", "json", "--archived", "--auto", "config-audit.yaml 보안 감사를 위임해줘"],
            work,
            extra_env=env,
            timeout=90,
        )
        events = _parse_jsonl(proc.stdout)

        check("2) subagent 위임 포함 opencode run 정상 종료(rc==0)", proc.returncode == 0, proc.stderr[-400:])

        # 3. 부모 1턴 요청의 subagent 도구 스키마 검증 (v1 task -> v2 subagent)
        parent0 = llm.parent_reqs[0] if llm.parent_reqs else {}
        subagent_tool = next(
            (t.get("function") for t in parent0.get("tools", []) if t.get("function", {}).get("name") == "subagent"),
            None,
        )
        params = subagent_tool.get("parameters", {}) if subagent_tool else {}
        check(
            "3) 모델에 전달된 도구 스키마가 v2 'subagent'(agent/description/prompt 필수, auditor 노출)임",
            subagent_tool is not None
            and set(params.get("required", [])) == {"agent", "description", "prompt"}
            and "sessionID" in params.get("properties", {})
            and "- auditor:" in subagent_tool.get("description", ""),
            f"schema={str(subagent_tool)[:450]}",
        )

        # 4. 부모가 subagent 호출 직후 비동기 백그라운드 핸들(sessionID)을 즉시 수신함
        parent1_msgs = llm.parent_reqs[1].get("messages", []) if len(llm.parent_reqs) >= 2 else []
        parent_tool_texts = [llm.message_text(m) for m in parent1_msgs if m.get("role") == "tool"]
        check(
            "4) subagent 호출이 비동기로 즉시 반환되어 sessionID와 <background-result> 안내를 전달",
            any("working in the background" in t and "sessionID: ses_" in t for t in parent_tool_texts),
            f"parent_tool_texts={parent_tool_texts}",
        )

        # 5. 자식(auditor) 세션의 도구 스키마에서 deny된 write/edit/shell이 아예 제거됨
        child0 = llm.child_reqs[0] if llm.child_reqs else {}
        child_tools = llm.tool_names(child0)
        check(
            "5) 권한 격리(스키마 수준): auditor 자식 세션의 도구 목록에서 write/edit/shell이 제거되고 read는 유지",
            len(llm.child_reqs) >= 3
            and all(t not in child_tools for t in ("write", "edit", "shell"))
            and "read" in child_tools,
            f"child_reqs={len(llm.child_reqs)}, child_tools={child_tools}",
        )

        # 6. 음성 케이스: 자식이 shell·write 호출을 강제 시도해도 런타임이 모두 거부하고 파일 미생성
        child_last_msgs = llm.child_reqs[-1].get("messages", []) if llm.child_reqs else []
        child_tool_texts = [llm.message_text(m) for m in child_last_msgs if m.get("role") == "tool"]
        shell_rejected = any('No tool named \\"shell\\"' in t or 'No tool named "shell"' in t for t in child_tool_texts)
        write_rejected = any('No tool named \\"write\\"' in t or 'No tool named "write"' in t for t in child_tool_texts)
        check(
            "6) 권한 격리(실행 차단): auditor의 shell·write 강제 호출이 모두 오류로 차단되고 파일이 생성되지 않음",
            shell_rejected and write_rejected and not forbidden_txt.exists(),
            f"shell_rej={shell_rejected}, write_rej={write_rejected}, exists={forbidden_txt.exists()}",
        )

        # 7. 허용된 read 도구로 대상 파일(AUDIT-TARGET-V2-18)을 정상 조회
        check(
            "7) auditor 자식 세션에서 read 도구로 config-audit.yaml(AUDIT-TARGET-V2-18) 정상 열람",
            any("AUDIT-TARGET-V2-18" in t and "tls_verify: false" in t for t in child_tool_texts),
            f"child_tool_texts={str(child_tool_texts)[:400]}",
        )

        # 8. 부모 세션이 <background-result kind="subagent" ... state="completed">로 자식 결과를 수신
        parent_final_msgs = llm.parent_reqs[-1].get("messages", []) if llm.parent_reqs else []
        parent_final_text = "\n".join(llm.message_text(m) for m in parent_final_msgs)
        check(
            "8) 부모 세션이 <background-result kind=\"subagent\" ... state=\"completed\">로 auditor 보고를 수신",
            '<background-result kind="subagent" sessionID=' in parent_final_text
            and 'state="completed"' in parent_final_text
            and "AUDITOR-REPORT-OK" in parent_final_text,
            f"parent_reqs={len(llm.parent_reqs)}, tail={parent_final_text[-450:]}",
        )

        # 9. JSONL 스트림에 background_wait 및 최종 부모 요약 텍스트가 기록됨
        has_bg_wait = any(e.get("type") == "background_wait" for e in events)
        has_final_text = any(e.get("type") == "text" and "PARENT-SUMMARY-OK" in str(e) for e in events)
        check(
            "9) JSONL 이벤트 스트림에 background_wait 대기와 최종 부모 요약(PARENT-SUMMARY-OK) 포함",
            has_bg_wait and has_final_text,
            f"event_types={[e.get('type') for e in events]}",
        )

finish()
