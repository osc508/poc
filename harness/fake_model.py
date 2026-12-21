"""A pretend model behind an OpenAI-compatible API on 127.0.0.1, for driving
coding agents without a real one.

It answers everything with the same short Markdown message, except that a
prompt with "run it" in it gets a call to the tool `execute_bash`."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ANSWER = "Hello from the **pretend** model.\n\n- one\n- two"
USAGE = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def start(self, kind):
        self.send_response(200)
        self.send_header("content-type", kind)
        self.end_headers()

    def do_GET(self):
        self.start("application/json")
        self.wfile.write(json.dumps({"object": "list", "data": [{"id": "pretend-model", "object": "model"}]}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        if not body.get("stream"):
            self.start("application/json")
            self.wfile.write(json.dumps({
                "id": "1", "object": "chat.completion", "created": 0, "model": "pretend-model", "usage": USAGE,
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": ANSWER}}]}).encode())
            return
        self.start("text/event-stream")
        last = body["messages"][-1]
        self.event({"role": "assistant", "content": ""})
        if last["role"] == "user" and "run it" in json.dumps(last["content"]):
            self.event({"tool_calls": [{"index": 0, "id": "call_1", "type": "function", "function": {
                "name": "execute_bash", "arguments": json.dumps({"command": "echo from-the-tool"})}}]})
            self.event({}, "tool_calls")
        else:
            for word in ANSWER.split(" "):
                self.event({"content": word + " "})
            self.event({}, "stop")
        self.wfile.write(b"data: [DONE]\n\n")

    def event(self, delta, finish=None):
        chunk = {"id": "1", "object": "chat.completion.chunk", "created": 0, "model": "pretend-model",
                 "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
        if finish:
            chunk["usage"] = USAGE
        self.wfile.write(b"data: " + json.dumps(chunk).encode() + b"\n\n")
        self.wfile.flush()


def serve():
    """Start it on a free port. The server's `server_port` says which."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
