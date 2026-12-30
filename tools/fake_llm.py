"""공용 가짜 LLM 서버 (Python 표준 라이브러리만 사용) — 멀티 하네스 check.py 검증용.

OpenAI 호환 `/v1/chat/completions` 엔드포인트를 로컬 127.0.0.1 임시 포트에 띄운다.
opencode v1/v2, pi, omp 네 하네스 모두 이 서버에 연결하여 모델 한도나 비결정성 없이
도구 목록, 시스템 프롬프트, 스킬/규칙 주입, 도구 호출 차단 및 결과를 결정적으로 검증할 수 있다.

사용 예:
    with FakeLLM(script=[("tool", "read", {"filePath": ".env"}), "DONE"]) as llm:
        # opencode v2: OPENCODE_CONFIG_CONTENT = json.dumps(llm.opencode_provider_config())
        # pi:          models.json = llm.pi_models_json()
        # omp:         models.yml  = llm.omp_models_yml()
        ...
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class FakeLLM:
    def __init__(self, script: list[Any] | None = None, default: str = "FAKE-REPLY"):
        self.script = list(script or [])
        self.default = default
        self.requests: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._call_counter = 0
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length else b"{}"
                body = json.loads(raw.decode("utf-8", errors="replace"))
                with outer._lock:
                    outer.requests.append(body)
                    # 제목 생성·요약·보조 프로브(tools 없음)에는 script를 소비하지 않는다.
                    reply = outer.script.pop(0) if (outer.script and body.get("tools")) else outer.default
                outer._send(self, body, reply)

            def log_message(self, *args):  # noqa: ARG002
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> "FakeLLM":
        self.thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.server.shutdown()
        self.server.server_close()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    # -- harness-specific provider configs ------------------------------------
    def opencode_provider_config(self, provider: str = "fake", model: str = "echo") -> dict[str, Any]:
        """opencode v1/v2 OPENCODE_CONFIG_CONTENT 용 provider 설정 조각."""
        return {
            "provider": {
                provider: {
                    "npm": "@ai-sdk/openai-compatible",
                    "name": provider,
                    "options": {"baseURL": self.base_url, "apiKey": "demo-key"},
                    "models": {
                        model: {
                            "name": model,
                            "tool_call": True,
                            "limit": {"context": 128000, "output": 8192},
                        }
                    },
                }
            }
        }

    # Backwards-compatible alias
    provider_config = opencode_provider_config

    def pi_models_json(self, provider: str = "fake", model: str = "echo") -> dict[str, Any]:
        """pi 1.11.0 models.json 형식."""
        return {
            "providers": {
                provider: {
                    "baseUrl": self.base_url,
                    "apiKey": "demo-key",
                    "api": "openai-completions",
                    "models": [
                        {
                            "id": model,
                            "name": model,
                            "contextWindow": 128000,
                            "maxTokens": 8192,
                            "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0},
                        }
                    ],
                }
            }
        }

    def omp_models_yml(self, provider: str = "fake", model: str = "echo") -> str:
        """omp 19.8.11 models.yml 형식."""
        return (
            "providers:\n"
            f"  {provider}:\n"
            f"    baseUrl: {self.base_url}\n"
            "    apiKey: demo-key\n"
            "    api: openai-completions\n"
            "    models:\n"
            f"      - id: {model}\n"
            f"        name: {model}\n"
            "        contextWindow: 128000\n"
            "        maxTokens: 8192\n"
        )

    # -- inspection helpers ---------------------------------------------------
    def main_requests(self) -> list[dict[str, Any]]:
        """도구 목록이 포함된 실제 에이전트 턴 요청만 반환한다."""
        return [r for r in self.requests if r.get("tools")]

    @staticmethod
    def tool_names(request: dict[str, Any]) -> list[str]:
        return sorted(t["function"]["name"] for t in request.get("tools", []) if "function" in t)

    @staticmethod
    def message_text(message: dict[str, Any]) -> str:
        content = message.get("content")
        if isinstance(content, list):
            return "\n".join(p.get("text", "") for p in content if isinstance(p, dict))
        return content or ""

    def tool_results(self) -> list[str]:
        """모든 메인 요청에 실린 role=tool 메시지 텍스트를 순서대로 중복 제거해 반환한다."""
        out: list[str] = []
        for req in self.main_requests():
            for msg in req.get("messages", []):
                if msg.get("role") == "tool":
                    txt = self.message_text(msg)
                    if txt not in out:
                        out.append(txt)
        return out

    def all_text(self) -> str:
        return json.dumps(self.requests, ensure_ascii=False)

    # -- response generation --------------------------------------------------
    def _send(self, handler: BaseHTTPRequestHandler, body: dict[str, Any], reply: Any) -> None:
        stream = bool(body.get("stream"))
        if isinstance(reply, tuple):
            _, name, args = reply
            self._call_counter += 1
            call_id = f"call_{self._call_counter}"
            delta: dict[str, Any] = {
                "tool_calls": [
                    {
                        "index": 0,
                        "id": call_id,
                        "type": "function",
                        "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)},
                    }
                ]
            }
            finish = "tool_calls"
            message: dict[str, Any] = {"role": "assistant", "content": None, "tool_calls": delta["tool_calls"]}
        else:
            delta = {"content": str(reply)}
            finish = "stop"
            message = {"role": "assistant", "content": str(reply)}

        usage = {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13}
        base = {"id": "fake-1", "object": "chat.completion.chunk", "created": 0, "model": body.get("model", "echo")}

        if not stream:
            data = json.dumps(
                {
                    **base,
                    "object": "chat.completion",
                    "usage": usage,
                    "choices": [{"index": 0, "message": message, "finish_reason": finish}],
                },
                ensure_ascii=False,
            ).encode("utf-8")
            handler.send_response(200)
            handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(data)))
            handler.end_headers()
            handler.wfile.write(data)
            return

        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream")
        handler.end_headers()

        def emit(obj: dict[str, Any]) -> None:
            handler.wfile.write(("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode("utf-8"))
            handler.wfile.flush()

        emit({**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]})
        emit({**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]})
        emit({**base, "choices": [{"index": 0, "delta": {}, "finish_reason": finish}], "usage": usage})
        handler.wfile.write(b"data: [DONE]\n\n")
        handler.wfile.flush()
