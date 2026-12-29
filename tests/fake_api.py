"""A stand-in for the Messages API, so the real Claude Code can run without an account.

It writes answer.txt once per task and reports fixed token counts. Requests that
contain MARKER, the text of the tested skill, get fewer output tokens.
"""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MARKER = "ANSWER-BRIEFLY-MARKER"


class FakeAPI:
    def __init__(self, output=1000, output_with_marker=400):
        self.requests = []
        self.output, self.output_with_marker = output, output_with_marker
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _send(self, body, kind="application/json"):
                self.send_response(200)
                self.send_header("content-type", kind)
                self.send_header("content-length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_HEAD(self):
                self._send(b"")

            def do_GET(self):
                self._send(b"{}")

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["content-length"])) or b"{}")
                if "messages" not in body:
                    return self._send(b"{}")
                if "count_tokens" in self.path:
                    return self._send(b'{"input_tokens": 10}')
                message = outer.reply(body)
                if body.get("stream"):
                    return self._send(events(message), "text/event-stream")
                self._send(json.dumps(message).encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()

    def reply(self, body):
        self.requests.append(body)
        text = json.dumps(body)
        content = [{"type": "text", "text": "Done."}]
        folder = re.search(r"working directory: (.+?)\\n", text)
        if body.get("tools") and "Write answer.txt" in text and '"tool_result"' not in text and folder:
            path = json.loads(f'"{folder[1]}"') + "/answer.txt"
            content.append({
                "type": "tool_use", "id": f"toolu_{len(self.requests)}", "name": "Write",
                "input": {"file_path": path, "content": "42"},
            })
        return {
            "id": f"msg_{len(self.requests)}", "type": "message", "role": "assistant",
            "model": body["model"], "content": content, "stop_sequence": None,
            "stop_reason": "tool_use" if len(content) > 1 else "end_turn",
            "usage": {
                "input_tokens": 100, "cache_read_input_tokens": 20_000, "cache_creation_input_tokens": 5_000,
                "cache_creation": {"ephemeral_5m_input_tokens": 2_000, "ephemeral_1h_input_tokens": 3_000},
                "output_tokens": self.output_with_marker if MARKER in text else self.output,
            },
        }


def events(message):
    out = [("message_start", {"message": {**message, "content": [], "stop_reason": None}})]
    for i, block in enumerate(message["content"]):
        is_text = block["type"] == "text"
        empty = {"type": "text", "text": ""} if is_text else {**block, "input": {}}
        delta = (
            {"type": "text_delta", "text": block["text"]}
            if is_text
            else {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}
        )
        out += [
            ("content_block_start", {"index": i, "content_block": empty}),
            ("content_block_delta", {"index": i, "delta": delta}),
            ("content_block_stop", {"index": i}),
        ]
    ending = {"stop_reason": message["stop_reason"], "stop_sequence": None}
    out += [("message_delta", {"delta": ending, "usage": message["usage"]}), ("message_stop", {})]
    return "".join(f"event: {n}\ndata: {json.dumps({'type': n, **d})}\n\n" for n, d in out).encode()
