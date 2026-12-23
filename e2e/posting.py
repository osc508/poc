#!/usr/bin/env python3
"""Posting (~/osc508/posting-osc508, branch osc508): an API client built on Textual.

Build: uv venv && uv pip install -e "../textual-osc508[syntax]" -e ../textual-autocomplete-osc508 -e ../python -e .

A request is opened, edited and sent to a server on 127.0.0.1, with keys and with the actions a
screen reader would use. Then jump mode, the command palette, and a failed request."""
import http.server
import pathlib
import tempfile
import threading

from common import Run, Terminal, repo

r = Run("posting")
posting = r.need(repo("posting") / ".venv/bin/posting", "See the top of this script.")


class Api(http.server.BaseHTTPRequestHandler):
    seen = []

    def do_GET(self):
        size = int(self.headers.get("content-length") or 0)
        self.seen.append((self.command, self.path, self.rfile.read(size).decode()))
        found = self.path.startswith("/plants")
        body = b'{"plants": ["fern", "moss"]}' if found else b'{"error": "no such thing"}'
        self.send_response(200 if found else 404)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_GET

    def log_message(self, *args):
        pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Api)
threading.Thread(target=server.serve_forever, daemon=True).start()
port = server.server_port
base = f"http://127.0.0.1:{port}"
SUBS = [(str(port), "PORT"), (r"\d+\.\d+ms", "TIME"), (r'text "\S+@\S+"', 'text "USER@HOST"'),
        (r"(?m)^.*(text \"Posting) [\d.]+\"", r'  \1 VERSION"')]

collection = pathlib.Path(tempfile.mkdtemp(prefix="osc508-posting-")) / "garden"
(collection / "admin").mkdir(parents=True)
(collection / "plants.posting.yaml").write_text(
    f"name: List plants\ndescription: Everything that grows here\nurl: {base}/plants\n"
    "headers:\n- name: Accept\n  value: application/json\n- name: X-Trace\n  value: 'on'\n")
(collection / "add.posting.yaml").write_text(
    f"name: Add a plant\nmethod: POST\nurl: {base}/plants\nbody:\n  content: '{{\"name\": \"ivy\"}}'\n")
(collection / "admin" / "missing.posting.yaml").write_text(f"name: Missing\nurl: {base}/nothing\n")

with Terminal([posting, "--collection", str(collection)], cwd=str(collection), isolate=True, rows=44, cols=120) as t:
    def item(label):
        return t.find("treeitem", contains=label)

    t.wait_for_tree(timeout=20, min_nodes=20)
    t.settle(1)
    r.tree("start", t, SUBS)
    r.check(t.focused().get("label") == "URL", "the URL has the focus")

    t.act(t.find("tree", "Requests"), "focus")
    t.settle()
    r.check(t.focused().get("role") == "tree", "focus moves to the request list")
    t.act(item("List plants"), "click")
    t.settle(1)
    r.check(item("List plants")["label"] == "GET List plants, open", "click opens a request, and it says so")
    r.check(t.find("combobox", "URL").get("value") == f"{base}/plants", "its URL is in the URL field")
    t.keys("<down>")
    t.settle()
    r.check(t.current().get("role") == "treeitem", "arrow keys move through the list")
    r.tree("open", t, SUBS)

    row = t.find("row", contains="X-Trace")
    t.act(row, "focus")
    t.settle()
    t.keys("<space>")
    t.settle()
    r.check(t.current().get("label") == "X-Trace, on, disabled", "Space turns a header off, and it says so")

    t.act(t.find("combobox", "URL"), "set_value", value={"value": f"{base}/plants?size=big"})
    t.settle()
    t.act(t.find("button", "Send", actions=["click", "focus"]), "click")
    t.wait(lambda: Api.seen, "the request")
    t.settle(1)
    r.check(Api.seen == [("GET", "/plants?size=big", "")], "Send sends the edited request")
    r.check("Response 200 OK" in str(t.announcements), "the response is announced")
    r.check("fern" in t.find("textbox", "Response body").get("value", ""), "and its body can be read")
    r.tree("response", t, SUBS)

    t.keys("<c-o>")
    t.settle(1)
    r.check(t.find("text", "w, Body tab") is not None, "jump mode says what each key is for")
    r.tree("jump", t, SUBS)
    t.keys("w")
    t.settle(1)
    r.check(t.find("tab", "Body", selected=True) is not None, "and jumps there")

    t.act(item("Missing"), "click")
    t.settle(1)
    t.keys("<c-j>")
    t.wait(lambda: len(Api.seen) == 2, "the second request")
    t.settle(1)
    r.check("Response 404 Not Found" in str(t.announcements), "so is one that failed")

    t.act(t.find("combobox", "Method"), "expand")
    t.settle(1)
    r.check(t.current().get("label") == "GET", "expanding the method list goes to the current one")
    t.keys("<down>")
    t.settle()
    r.check(t.current().get("label") == "POST", "and arrow keys move through it")
    r.tree("method", t, SUBS)
    t.keys("<enter>")
    t.settle()
    r.check(t.find("combobox", "Method").get("value") == "POST", "Enter picks one")

    t.keys("<c-p>")
    t.settle(1)
    t.keys("quit")
    t.settle(1)
    r.check("Quit" in t.current().get("label", ""), "the command palette points at a command")
    t.keys("<enter>")
    t.wait(lambda: t.exit_status is not None or t.drained, "the app to leave", timeout=20)
    t.close()
    r.check(t.exit_status == 0 and t.drained, "leaving drains the terminal's messages")
    r.problems("posting", t)

server.shutdown()
r.finish()
