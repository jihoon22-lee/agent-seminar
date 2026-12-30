"""V2-16 검증: opencode serve HTTP API(Basic 인증·401 거부·OpenAPI) 및 --server 원격 실행 확인."""
import base64
import json
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "tools"))
from fake_llm import FakeLLM  # noqa: E402
from harness_test import OpenCodeV2Sandbox, _parse_json, _parse_jsonl, check, finish, strip_ansi  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent


def http_get(url: str, basic_auth: tuple[str, str] | None = None) -> tuple[int, str]:
    """HTTP GET 요청을 보내고 (status_code, body_text)를 반환한다."""
    headers: dict[str, str] = {}
    if basic_auth is not None:
        user, pwd = basic_auth
        token = base64.b64encode(f"{user}:{pwd}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8", errors="replace")


with OpenCodeV2Sandbox("v2-16") as sb:
    # 호스트 환경에 비밀번호 환경 변수가 설정되어 있을 가능성을 차단
    for key in ("OPENCODE_PASSWORD", "OPENCODE_SERVER_PASSWORD"):
        sb.env.pop(key, None)

    with FakeLLM(script=["SERVE-REMOTE-RUN-OK"]) as llm:
        sb.write_global_config(llm.opencode_provider_config())

        # 1. opencode serve를 임시 포트(0)에 기동
        server_proc = subprocess.Popen(
            [sb.bin, "serve", "--hostname", "127.0.0.1", "--port", "0"],
            cwd=str(HERE),
            env=dict(sb.env, PWD=str(HERE)),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        try:
            assert server_proc.stdout is not None
            line1 = strip_ansi(server_proc.stdout.readline()).strip()
            line2 = strip_ansi(server_proc.stdout.readline()).strip()

            url_match = re.search(r"http://127\.0\.0\.1:\d+", line1)
            pw_match = re.search(r"^server password\s+(\S+)$", line2)
            url = url_match.group(0) if url_match else ""
            password = pw_match.group(1) if pw_match else ""

            check(
                "opencode serve 기동 시 listening URL과 자동 생성 password 2줄 출력",
                bool(url and password),
                f"line1={line1!r}, line2={line2!r}",
            )

            if url and password:
                # 2. 비인증 요청 401 거부 확인 (/api/info 및 /openapi.json)
                st_unauth_info, body_unauth_info = http_get(f"{url}/api/info")
                st_unauth_spec, _ = http_get(f"{url}/openapi.json")
                check(
                    "비인증 GET /api/info 및 /openapi.json 요청은 HTTP 401로 거부됨",
                    st_unauth_info == 401 and st_unauth_spec == 401 and "UnauthorizedError" in body_unauth_info,
                    f"info={st_unauth_info} {body_unauth_info[:180]}, openapi={st_unauth_spec}",
                )

                # 3. 잘못된 비밀번호로 Basic 인증 시 401 거부 확인
                st_wrong, body_wrong = http_get(f"{url}/api/info", basic_auth=("opencode", "wrong-password-xyz"))
                check(
                    "잘못된 비밀번호의 Basic 인증 요청도 HTTP 401로 거부됨",
                    st_wrong == 401,
                    f"status={st_wrong}, body={body_wrong[:180]}",
                )

                # 4. 올바른 Basic 인증(opencode:<password>)으로 /api/info 조회
                st_info, body_info = http_get(f"{url}/api/info", basic_auth=("opencode", password))
                info = json.loads(body_info) if st_info == 200 else {}
                check(
                    "Basic 인증 GET /api/info가 200 OK와 version/pid/urls JSON 반환",
                    st_info == 200 and info.get("pid") == server_proc.pid and url in info.get("urls", []),
                    f"status={st_info}, info={info}",
                )

                # 5. 인증된 GET /openapi.json 스펙 확인
                st_spec, body_spec = http_get(f"{url}/openapi.json", basic_auth=("opencode", password))
                spec = json.loads(body_spec) if st_spec == 200 else {}
                paths = spec.get("paths", {})
                check(
                    "Basic 인증 GET /openapi.json이 OpenAPI 3.1 스펙과 핵심 API 경로를 노출",
                    st_spec == 200
                    and str(spec.get("openapi", "")).startswith("3.")
                    and "/api/info" in paths
                    and "/api/session" in paths,
                    f"status={st_spec}, openapi={spec.get('openapi')}, sample_paths={list(paths)[:8]}",
                )

                # 6. 비밀번호 없이 opencode api --server 호출 시 실패(음성 케이스)
                proc_noauth = sb.opencode(["api", "--server", url, "GET", "/api/info"], HERE, standalone=False)
                check(
                    "비밀번호 없이 opencode api --server 호출 시 인증 오류로 실패(rc!=0)",
                    proc_noauth.returncode != 0 and "OPENCODE_PASSWORD" in proc_noauth.stderr,
                    f"rc={proc_noauth.returncode}, err={proc_noauth.stderr[:250]}",
                )

                # 7. OPENCODE_PASSWORD 전달 시 opencode api --server 정상 동작
                proc_api = sb.opencode(
                    ["api", "--server", url, "GET", "/api/info"],
                    HERE,
                    standalone=False,
                    extra_env={"OPENCODE_PASSWORD": password},
                )
                api_json = _parse_json(proc_api.stdout, proc_api.stderr) if proc_api.returncode == 0 else {}
                check(
                    "OPENCODE_PASSWORD와 함께 opencode api --server GET /api/info 성공",
                    proc_api.returncode == 0 and api_json.get("pid") == server_proc.pid,
                    f"rc={proc_api.returncode}, out={proc_api.stdout[:200]}, err={proc_api.stderr[:200]}",
                )

                # 8. opencode run --server로 실행 중인 서버에 원격 프롬프트 실행
                proc_run = sb.opencode(
                    [
                        "run",
                        "--server",
                        url,
                        "-m",
                        "fake/echo",
                        "--format",
                        "json",
                        "--auto",
                        "--title",
                        "Remote Server Demo",
                        "원격 서버로 실행해줘",
                    ],
                    HERE,
                    standalone=False,
                    extra_env={"OPENCODE_PASSWORD": password},
                )
                events = _parse_jsonl(proc_run.stdout)
                run_sid = next((e.get("sessionID") for e in events if e.get("sessionID")), None)
                check(
                    "opencode run --server 실행 성공 및 FakeLLM 응답 수신",
                    proc_run.returncode == 0
                    and any(e.get("type") == "text" and "SERVE-REMOTE-RUN-OK" in str(e) for e in events)
                    and len(llm.main_requests()) >= 1,
                    f"rc={proc_run.returncode}, err={proc_run.stderr[:250]}, events={events[-2:]}",
                )

                # 9. 실행한 원격 세션이 서버의 /api/session 목록에 반영되었는지 확인
                st_ses, body_ses = http_get(f"{url}/api/session", basic_auth=("opencode", password))
                ses_payload = json.loads(body_ses) if st_ses == 200 else {}
                ses_items = ses_payload.get("data", []) if isinstance(ses_payload, dict) else []
                check(
                    "GET /api/session에 opencode run --server로 생성한 세션이 기록됨",
                    st_ses == 200
                    and any(s.get("id") == run_sid and s.get("title") == "Remote Server Demo" for s in ses_items),
                    f"status={st_ses}, run_sid={run_sid}, items={ses_items[:3]}",
                )
        finally:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()
                server_proc.wait(timeout=5)

    check("finally 블록에서 opencode serve 프로세스가 정상 종료됨", server_proc.poll() is not None)

finish()
