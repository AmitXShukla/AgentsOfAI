import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))


class FakeOllama(BaseHTTPRequestHandler):
    """Speaks like the Ollama program, but gives the answers that a test asks for."""

    def do_GET(self):                                   # "which models do you have?"
        self.reply({"models": [{"model": name} for name in self.server.models]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/embed":                   # a text becomes numbers: one for each word that a test knows
            texts = body["input"] if isinstance(body["input"], list) else [body["input"]]
            self.reply({"model": body["model"], "embeddings": [self.server.numbers(text) for text in texts]})
            return
        self.server.asked.append(body)
        message = self.server.answers.pop(0)
        if isinstance(message, str):
            message = {"content": message}
        if "error" in message:
            self.reply({"error": message["error"]}, status=500)
            return
        reply = {"model": body["model"], "created_at": "2026-12-27T00:00:00Z", "done": True,
                 "done_reason": "stop", "message": {"role": "assistant", "content": "", **message}}
        self.reply(reply)

    def reply(self, reply, status=200):
        data = json.dumps(reply).encode() + b"\n"
        self.send_response(status)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture
def ollama(monkeypatch):
    """A pretend Ollama on this computer. Tests put answers in, and see what was asked."""
    server = HTTPServer(("127.0.0.1", 0), FakeOllama)
    server.answers, server.asked, server.models = [], [], []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("OLLAMA_HOST", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield server
    server.shutdown()
    server.server_close()
