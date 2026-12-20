"""Private scripted OpenAI-compatible endpoint for Stage A (loopback only, no credentials, no inference).

Responses are fixed by fixture and call index. Every request and response is recorded; anything unexpected
(path, model, extra call, a request whose shape differs from the step's expected role) is rejected with HTTP 400/404
and recorded as unexpected. A step may instead reply with a provider error, after a delay, or without usage.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .agent import SUMMARY_CONTINUATION_TEXT, SUMMARY_STANDALONE_PREFIX

TASK, CONTINUATION, STANDALONE = "task", "summary_continuation", "summary_standalone"


def request_role(body: dict) -> str | None:
    """Shape of a chat request: a task turn, a native continuation summary (same tools, pause text last) or a native
    standalone summary (no tools, one user message with the summary prompt); None for anything else."""
    msgs = body.get("messages") or []
    last = msgs[-1].get("content") if msgs and msgs[-1].get("role") == "user" else None
    if body.get("tools"):
        return CONTINUATION if last == SUMMARY_CONTINUATION_TEXT else TASK
    if len(msgs) == 1 and isinstance(last, str) and last.startswith(SUMMARY_STANDALONE_PREFIX):
        return STANDALONE
    return None

MAX_BODY = 8 * 1024 * 1024


class ScriptedEndpoint:
    def __init__(self, fixture_id: str, steps: list[dict], model: str):
        """steps: [{"content": str, "tool_calls": [{"name": str, "arguments": str}], "completion_tokens": int,
        "prompt_tokens": int | None, "reasoning": str | None, "expect": task|summary_continuation|summary_standalone,
        "error": {"status": int, "body": dict} | None, "delay_s": float, "usage": False to omit,
        "finish_reason": str}] in call order."""
        self.fixture_id, self.steps, self.model = fixture_id, steps, model
        self.records, self.unexpected = [], []
        self._lock = threading.Lock()
        self._closing = threading.Event()
        ep = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, obj):
                data = json.dumps(obj).encode("utf-8")
                try:
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except ConnectionError:  # the client abandoned the request (operator time stop); already recorded
                    pass

            def do_GET(self):
                if self.path.rstrip("/") == "/v1/models":
                    return self._send(200, {"object": "list", "data": [{"id": ep.model, "object": "model"}]})
                ep.unexpected.append({"method": "GET", "path": self.path})
                self._send(404, {"error": {"message": "unexpected path"}})

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                if self.path.rstrip("/") != "/v1/chat/completions" or n > MAX_BODY:
                    ep.unexpected.append({"method": "POST", "path": self.path, "bytes": n})
                    return self._send(404, {"error": {"message": "unexpected path"}})
                body = json.loads(self.rfile.read(n))
                code, resp = ep.answer(body)
                self._send(code, resp)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_port}/v1"

    def answer(self, body: dict):
        with self._lock:
            idx = len(self.records)
            if (body.get("model") != self.model or idx >= len(self.steps) or "max_tokens" in body
                    or request_role(body) != self.steps[idx].get("expect", TASK)):
                self.unexpected.append({"index": idx, "model": body.get("model"), "role": request_role(body), "request": body})
                return 400, {"error": {"message": "unexpected request"}}
            step = self.steps[idx]
            if step.get("error"):
                rec = {"index": idx, "request": body, "response": None, "error": step["error"]}
                self.records.append(rec)
                return step["error"]["status"], step["error"]["body"]
            if step.get("delay_s"):
                self.records.append({"index": idx, "request": body, "response": None, "delayed_s": step["delay_s"]})
                self._closing.wait(step["delay_s"])  # released early when the endpoint closes
                return 503, {"error": {"message": "delayed response abandoned"}}
            calls = [c["raw"] if "raw" in c else {"id": f"call_{self.fixture_id}_{idx:03d}_{j}", "type": "function",
                                                 "function": {"name": c["name"], "arguments": c["arguments"]}}
                     for j, c in enumerate(step.get("tool_calls", []))]  # "raw": a provider tool call sent verbatim
            msg = {"role": "assistant", "content": step.get("content")}
            if calls:
                msg["tool_calls"] = calls
            if step.get("reasoning"):
                msg["reasoning_content"] = step["reasoning"]
            prompt_tokens = step.get("prompt_tokens")
            if prompt_tokens is None:
                prompt_tokens = len(json.dumps(body.get("messages", []))) // 4
            usage = {"prompt_tokens": prompt_tokens, "completion_tokens": step["completion_tokens"],
                     "total_tokens": prompt_tokens + step["completion_tokens"]}
            finish = step.get("finish_reason") or ("tool_calls" if calls else "stop")
            resp = {"id": f"cmpl_{self.fixture_id}_{idx:03d}", "object": "chat.completion", "created": 0,
                    "model": self.model, "choices": [{"index": 0, "message": msg, "finish_reason": finish}]}
            if step.get("usage", True) is not False:
                resp["usage"] = usage
            self.records.append({"index": idx, "request": body, "response": resp})
            return 200, resp

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self._closing.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
