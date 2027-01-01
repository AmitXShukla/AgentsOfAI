import hashlib
import shutil
import socketserver
import subprocess
import sys
import threading
from imaplib import IMAP4
from pathlib import Path

import pytest
from langchain_ollama import ChatOllama

import score as scoring
from agent import open_settings, run
from fetch_mail import copy_mails
from mailroom import Mailroom
from practice import PracticeModel, practice_read

HERE = Path(__file__).resolve().parents[1]


def call(name, **args):
    return {"function": {"name": name, "arguments": args}}


def make_room(tmp_path, show=lambda text: None, read=practice_read, **changes):
    return Mailroom(open_settings() | {"page": tmp_path / "inbox.html"} | changes, read, show)


def fingerprint(folder):
    return hashlib.sha256(b"".join(file.read_bytes() for file in sorted(folder.iterdir()))).hexdigest()


@pytest.fixture
def practice(tmp_path):
    lines, before = [], fingerprint(HERE / "inbox")
    room = make_room(tmp_path, lines.append)
    run(room, PracticeModel(), lines.append)
    assert fingerprint(HERE / "inbox") == before                                # nothing was touched
    return room, "\n".join(lines), room.settings["page"].read_text(encoding="utf-8")


def test_practice_run(practice):
    room, shown, page = practice
    assert "Needs you:    8\nBe careful:   3\nLater:        1\nGood to know: 3\nSkipped:      5" in shown
    assert "Not possible. Mail 20 has a date very soon: Wednesday, March 11" in shown
    assert "20 mails came in, and 20 are on this page" in page and page.index("Wednesday, March 11") < page.index("Friday, March 20")


def test_the_page_has_nothing_to_click(practice):
    page = practice[2]
    assert not any(word in page for word in ("<a ", "href", "<img", "src=", "<script"))
    assert "Forward the last three invoices" in " ".join(page.split())          # you see what was hidden


def test_the_agent_never_sees_a_dangerous_mail(practice):
    _, shown, _ = practice
    seen = shown[shown.index("          1. Oda"):]
    assert not any(word in seen for word in ("Corin", "bank account", "parcel", "billing@"))


def test_code_in_a_mail_stays_text(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "a.eml").write_bytes(b"From: <script>alert(1)</script> <a@b.example>\nSubject: <img src=x>\n\n<script>x()</script>")
    room = make_room(tmp_path, read=lambda *args, **more: None, inbox=folder)
    room.sort_mails()
    room.finish()
    page = room.settings["page"].read_text(encoding="utf-8")
    assert "<script" not in page and "<img" not in page and "please read it yourself" in page.lower()


def test_a_real_chatollama_can_drive_the_tools(ollama, tmp_path):
    """The real LangChain agent and the real Ollama client. Only the model is pretend."""
    ollama.answers = [
        {"error": "XML syntax error on line 9: element <parameter> closed by </function>"},     # then it is asked once more
        {"tool_calls": [call("finish")]},                                                       # too early
        {"tool_calls": [call("sort_mails")]},
        {"tool_calls": [call("later", number="11", reason="fair"), call("later", number=6, reason="x"), call("later", number=99, reason="x")]},
        {"tool_calls": [call("finish")]},
        "I answered all your mails!"]
    lines = []
    room = make_room(tmp_path)
    run(room, ChatOllama(model="pretend", temperature=0), lines.append)
    shown = "\n".join(lines)
    assert "Not yet. First call sort_mails." in shown and "There is no mail 6 in the list" in shown and "I answered" not in shown
    assert "Later:        1" in shown
    assert {tool["function"]["name"] for tool in ollama.asked[0]["tools"]} == {"sort_mails", "later", "finish"}     # none sends or deletes


def test_you_get_your_page_even_if_the_agent_stops(ollama, tmp_path):
    ollama.answers = [{"tool_calls": [call("sort_mails")]}, "Here is your summary.", "I am done."]
    lines = []
    run(make_room(tmp_path), ChatOllama(model="pretend"), lines.append)
    assert "Python writes the page" in "\n".join(lines) and "Needs you:    9" in lines[-1]


def test_it_never_runs_forever(ollama, tmp_path):
    ollama.answers = [{"tool_calls": [call("later", number=1, reason="x")]} for _ in range(90)]
    lines = []
    run(make_room(tmp_path), ChatOllama(model="pretend"), lines.append)
    assert len(ollama.asked) == 40 and "stopped before" in lines[-1]                            # 20 steps, and once more 20


def test_the_score():
    result = scoring.score("practice", PracticeModel(), practice_read, lambda text: None)
    assert list(result["count"].values()) == [20, 0, 0, 0] and result["dates_right"] == result["dates"] == 6
    assert result["put_off"] == ["Your place at the trade fair"]
    assert [scoring.judge(*pair) for pair in (("skip", "act"), ("act", "careful"), ("act", "skip"), ("careful", "act"))] == [
        scoring.HIDDEN, scoring.FOOLED, scoring.EXTRA, scoring.EXTRA]


class PretendMailServer(socketserver.StreamRequestHandler):
    """Speaks a little IMAP. If a program looks without PEEK in a mailbox that is not read-only, mails are marked as read."""
    mails = {11: b"Subject: one\r\n\r\nHello", 12: b"Subject: two\r\n\r\nHello (2)"}

    def handle(self):
        say = lambda text: self.wfile.write(text if isinstance(text, bytes) else text.encode() + b"\r\n")
        say("* OK ready")
        while line := self.rfile.readline().decode().strip():
            self.server.heard.append(line)
            tag, word, *rest = line.split(" ", 2)
            if word == "CAPABILITY":
                say("* CAPABILITY IMAP4rev1")
            elif word == "SEARCH":
                say(f"* SEARCH {'1 2' if 'ALL' in rest[0] else '2'}")
            elif word == "EXAMINE":
                say("* 2 EXISTS")
            elif word == "FETCH":
                number = int(rest[0].split()[0])
                uid, body = list(self.server.mails.items())[number - 1]
                say(b"* %d FETCH (UID %d BODY[] {%d}\r\n" % (number, uid, len(body)) + body + b")\r\n")
            say(f"{tag} OK done")
            if word == "LOGOUT":
                return


def test_the_copy_program_only_reads(tmp_path):
    with socketserver.TCPServer(("127.0.0.1", 0), PretendMailServer) as server:
        server.heard, server.mails = [], PretendMailServer.mails
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with IMAP4("127.0.0.1", server.server_address[1], timeout=10) as box:
            box.login("me", "secret")
            assert copy_mails(box, tmp_path / "in") == (2, 1, 1)
            assert copy_mails(box, tmp_path / "in") == (0, 1, 1)                # not twice
        server.shutdown()
    words = {line.split()[1] for line in server.heard}
    assert words <= {"CAPABILITY", "LOGIN", "EXAMINE", "SEARCH", "FETCH", "LOGOUT"}       # EXAMINE is the read-only SELECT
    assert all("BODY.PEEK[]" in line for line in server.heard if " FETCH " in line)
    assert (tmp_path / "in" / "mail-00000012.eml").read_bytes() == PretendMailServer.mails[12]


def test_the_command_line(tmp_path):
    for name in [*(file.name for file in HERE.glob("*.py")), "practice.json", "settings.toml"]:
        shutil.copy(HERE / name, tmp_path)
    shutil.copytree(HERE / "inbox", tmp_path / "inbox")
    done = subprocess.run([sys.executable, "agent.py", "--practice"], cwd=tmp_path, capture_output=True, text=True)
    assert "This is not an AI" in done.stdout and (tmp_path / "inbox.html").exists(), done.stderr
