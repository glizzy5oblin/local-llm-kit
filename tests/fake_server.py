"""Stands in for llama-server in the tests. It takes the same options and answers like a simple, well-behaved model."""
import json, re, socket, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

arg = lambda n: sys.argv[sys.argv.index(n) + 1]
if "--not-a-flag" in sys.argv: sys.exit("error: invalid argument: --not-a-flag")
tokens = lambda s: len(s) // 4 + 1
speed = 50 + 5 * int(arg("-t")) if "-t" in sys.argv else 50   # more threads are faster, so that tuning has something to find

def reply(b):
    """Returns (text, tool calls) for a chat request."""
    ms = b["messages"]; last = ms[-1]; task = next(m["content"] for m in ms if m["role"] == "user")
    names = [t["function"]["name"] for t in b.get("tools", [])]; done = [m["content"] for m in ms if m["role"] == "tool"]
    if "replace_in_file" in names and "total with a bug" in task:
        steps = [("read_file", {"path": "mod2.py"}), ("replace_in_file", {"path": "mod2.py", "old_text": " - 1  # BUG", "new_text": ""})]
        return ("It was mod2.py.", []) if len(done) == 2 else ("", [steps[len(done)]])
    if "replace_in_file" in names:
        n = int(re.search(r"There are (\d+) files", task)[1])
        if len(done) < n: return "", [("read_file", {"path": f"site{len(done) + 1:02d}.log"})]
        return "\n".join(f"site{i:02d}.log: {re.search(r'SITE_CODE=(.+)', d)[1]}" for i, d in enumerate(done, 1)), []
    if "set_timer" in names and "timer" in task: return ("Done.", []) if done else ("", [("set_timer", {"seconds": 5100})])
    codes = re.findall(r"the (\w+) vault code is (\d+)", last["content"])
    if codes: return ", ".join(f"{c}: {v}" for c, v in codes), []
    if "1 March 2100" in task: return r"So it is \boxed{Monday}", []
    if "never closed" in task or "Site G9" in task: return "ANSWER: NOT FOUND", []
    return "This is a short answer that is several words long.", []

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, body, kind="application/json", code=200):
        self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self): self.send(b'{"status":"ok"}')
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/tokenize": return self.send(json.dumps({"tokens": [0] * tokens(b["content"])}).encode())
        n = tokens(json.dumps(b["messages"])); lane = int(arg("-c")) // int(arg("-np"))
        if n > lane: return self.send(json.dumps({"error": {"message": f"request ({n} tokens) exceeds the available context size ({lane} tokens)"}}).encode(), code=400)
        text, calls = reply(b); use = {"prompt_tokens": n, "completion_tokens": tokens(text) + 1, "total_tokens": n + tokens(text) + 1}
        if not b.get("stream"):
            m = {"role": "assistant", "content": text}
            if calls: m["tool_calls"] = [{"id": f"c{i}", "type": "function", "function": {"name": f, "arguments": json.dumps(a)}} for i, (f, a) in enumerate(calls)]
            return self.send(json.dumps({"choices": [{"message": m, "finish_reason": "tool_calls" if calls else "stop"}], "usage": use,
                                         "timings": {"predicted_per_second": float(speed), "prompt_per_second": speed * 10.0}}).encode())
        ev = [{"choices": [{"delta": {"content": w + " "}}]} for w in text.split()] + [{"choices": [{"delta": {}, "finish_reason": "stop"}]}, {"choices": [], "usage": use}]
        self.send(("".join(f"data: {json.dumps(e)}\n\n" for e in ev) + "data: [DONE]\n\n").encode(), "text/event-stream")

socket.getfqdn = lambda *a: "localhost"   # HTTPServer looks up this computer's name when it starts, which takes over 30 s on GitHub's Macs
ThreadingHTTPServer(("127.0.0.1", int(arg("--port"))), H).serve_forever()
