"""Stands between the frameworks and Ollama. It gives every framework the same settings, and it counts.

In practice mode there is no Ollama. Then a stand-in answers here, from practice.json. It is NOT an AI.
"""
import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SETTINGS = {"temperature": 0, "seed": 1, "max_tokens": 500, "reasoning_effort": "none", "stream": False}
DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))           # Ollama is on this computer


def text_of(message):
    content = message.get("content") or ""
    return content if isinstance(content, str) else " ".join(part.get("text", "") for part in content)


class Meter(BaseHTTPRequestHandler):
    def do_GET(self):                                   # "what have you counted?"
        self.answer(self.server.count)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        count = self.server.count
        count["calls"] += 1
        count["characters"] += len(json.dumps([body["messages"], body.get("tools", [])], ensure_ascii=False))
        self.server.bodies.append(body)
        if self.server.script is not None:
            self.answer(self.stand_in(body))
            return
        body = {name: value for name, value in body.items() if name in ("messages", "tools")}
        request = urllib.request.Request(f"{self.server.ollama}/v1/chat/completions", headers={"Content-Type": "application/json"},
                                         data=json.dumps(body | SETTINGS | {"model": self.server.model}).encode())
        try:
            answer = json.loads(DIRECT.open(request, timeout=900).read())
        except urllib.error.HTTPError as error:         # such as a broken tool call. The program will ask once more
            self.answer({"error": {"message": error.read().decode(errors="replace")[:300], "type": "ollama"}}, 400)
            return
        usage = answer["usage"] = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0} | (answer.get("usage") or {})
        count["tokens_in"] += usage["prompt_tokens"]
        count["tokens_out"] += usage["completion_tokens"]
        self.answer(answer)

    def stand_in(self, body):
        """Plays one step of practice.json: the next one after the steps that are already in the conversation."""
        texts = [text_of(message) for message in body["messages"] if message["role"] == "user"]
        steps = next(steps for text, steps in self.server.script.items() if any(text in asked for asked in texts))
        done = sum(message["role"] == "assistant" for message in body["messages"])
        message = {"role": "assistant", "content": "Done."}
        if done < len(steps):
            name, values = steps[done]
            values = values if isinstance(values, str) else json.dumps(values, ensure_ascii=False)
            message = {"role": "assistant", "content": None, "tool_calls": [
                {"id": f"step-{done}", "type": "function", "function": {"name": name, "arguments": values}}]}
        return {"id": "practice", "object": "chat.completion", "created": 0, "model": "practice",
                "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls" if done < len(steps) else "stop"}],
                "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}

    def answer(self, reply, status=200):
        data = json.dumps(reply).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def start(model="", script=None, ollama="http://127.0.0.1:11434"):
    """Start the meter in the background. Close it with shutdown()."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), Meter)
    server.model, server.script, server.ollama, server.bodies = model, script, ollama.rstrip("/"), []
    server.count = {"calls": 0, "characters": 0, "tokens_in": 0, "tokens_out": 0}
    server.address = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def practice_script(path=Path(__file__).parent / "practice.json"):
    return json.loads(path.read_text(encoding="utf-8"))
