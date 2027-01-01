import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))


class FakeOllama(BaseHTTPRequestHandler):
    """Speaks like the Ollama program. Its answers come from the stand-in of this chapter, or from a test."""

    def do_GET(self):                                   # "which models do you have?"
        self.reply({"models": [{"model": name} for name in self.server.models]})

    def do_POST(self):
        import meter
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.asked.append((self.path, body))
        if self.path in ("/api/create", "/api/generate"):
            self.reply({"status": "success", "response": "", "done": True})
        elif self.server.answers:
            self.reply(*self.server.answers.pop(0))
        else:
            self.server.script = meter.practice_script()
            answer = meter.Meter.stand_in(self, body)
            self.reply(answer | {"usage": {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110}})

    def reply(self, reply, status=200):
        data = json.dumps(reply).encode() + b"\n"
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


@pytest.fixture
def ollama(monkeypatch):
    """A pretend Ollama on this computer. Tests put answers in, and see what was asked."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
    server.answers, server.asked, server.models = [], [], []
    server.address = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("OLLAMA_HOST", server.address)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    yield server
    server.shutdown()
    server.server_close()
