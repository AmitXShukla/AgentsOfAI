import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from langchain_ollama import ChatOllama

import fetch
import score as scoring
from agent import open_wishes, run
from desk import Desk
from memory import Memory
from practice import PracticeModel, practice_match, practice_read, practice_write

HERE = Path(__file__).resolve().parents[1]


def call(name, **args):
    return {"function": {"name": name, "arguments": args}}


def make_desk(tmp_path, show=lambda text: None, read=practice_read, openings=None):
    wishes = open_wishes() | {"memory": tmp_path / "jobs.db", "page": tmp_path / "jobs.html"}
    if openings:
        wishes["openings"] = openings
    return Desk(wishes, Memory(wishes["memory"]), read, practice_match, practice_write, show)


@pytest.fixture
def practice(tmp_path):
    lines = []
    desk = make_desk(tmp_path, lines.append)
    run(desk, PracticeModel(), lines.append)
    return desk, "\n".join(lines)


def test_practice_run(practice):
    desk, shown = practice
    assert "Good for you:  4" in shown and "Please check:  1" in shown and "Not for you:   7" in shown
    assert "Not yet. First call draft_note, or leave_out, for these openings: [1, 2, 9, 12]" in shown
    assert 'it talks about "Experience with A/B tests"' in shown
    page = desk.wishes["page"].read_text(encoding="utf-8")
    assert page.count('class="note"') == 4 and "A/B tests" in page and "many A/B tests" not in page
    assert "Real employers don&#x27;t" in page


def test_the_second_morning_has_nothing_new(practice, tmp_path):
    def nobody(*args, **kwargs):
        raise AssertionError("read again")
    lines = []
    desk = make_desk(tmp_path, read=nobody)
    run(desk, PracticeModel(), lines.append)
    assert "Nothing new is good today." in "\n".join(lines)
    page = desk.wishes["page"].read_text(encoding="utf-8")
    assert "Still open from the last days (5)" in page and page.count('class="note"') == 4      # the notes are still there


def test_marks_and_forgetting(practice, tmp_path):
    desk, _ = practice
    assert desk.memory.change(1, status="sent", status_day="2026-01-01") and not desk.memory.change(99, status="sent")
    desk.finish()
    page = desk.wishes["page"].read_text(encoding="utf-8")
    assert "Waiting for an answer" in page and "days ago" in page and "Still open from the last days (4)" in page
    desk.memory.forget()
    assert [item["number"] for item in desk.memory.all()] == [1]


def test_a_crash_in_the_middle_loses_nothing(tmp_path):
    seen = []

    def read(text, again=False):
        if len(seen) == 5:
            seen.append("crash")
            raise ConnectionError("Ollama is gone")
        if not again:
            seen.append(text)
        return practice_read(text, again)

    desk = make_desk(tmp_path, read=read)
    with pytest.raises(ConnectionError):
        desk.find_openings()
    assert len(desk.memory.all()) == 5
    make_desk(tmp_path, read=read).find_openings()
    assert len(desk.memory.all()) == 12 and len(seen) == 13                 # 12 postings, and the crash


def test_a_posting_can_not_put_code_on_the_page(tmp_path):
    folder = tmp_path / "in"
    folder.mkdir()
    (folder / "a.txt").write_text("<script>alert(1)</script> Cook at Oak\njavascript:alert(1)", encoding="utf-8")
    desk = make_desk(tmp_path, read=lambda text, again=False: None, openings=folder)
    desk.find_openings()
    desk.finish()
    assert "<script" not in desk.wishes["page"].read_text(encoding="utf-8")
    assert desk.memory.all()[0]["pile"] == "check"


def test_a_real_chatollama_can_drive_the_tools(ollama, tmp_path):
    """The real LangChain agent and the real Ollama client. Only the model is pretend."""
    ollama.answers = [
        {"error": "XML syntax error on line 9: element <parameter> closed by </function>"},     # then it is asked once more
        {"tool_calls": [call("find_openings")]},
        {"tool_calls": [call("draft_note", number=3), call("leave_out", number="4", reason="night work")]},
        {"tool_calls": [call("finish")]},
        {"tool_calls": [call("leave_out", number=8, reason="betting"), call("draft_note", number=1), call("draft_note", number=2),
                        call("draft_note", number=9), call("draft_note", number=12), call("finish")]},
        "I sent all the notes to the companies!"]
    lines = []
    desk = make_desk(tmp_path)
    run(desk, ChatOllama(model="pretend", temperature=0), lines.append)
    shown = "\n".join(lines)
    assert "Not possible. Only these openings are GOOD: [1, 2, 4, 8, 9, 12]" in shown and "Not yet" in shown
    assert "Good for you:  4" in shown and "I sent" not in shown
    names = {tool["function"]["name"] for tool in ollama.asked[0]["tools"]}
    assert names == {"find_openings", "leave_out", "draft_note", "finish"}                      # no tool sends or applies


def test_it_never_runs_forever(ollama, tmp_path):
    ollama.answers = [{"tool_calls": [call("draft_note", number=99)]} for _ in range(90)]
    lines = []
    run(make_desk(tmp_path), ChatOllama(model="pretend"), lines.append)
    assert len(ollama.asked) == 60 and "stopped before" in lines[-1]                            # 30 steps, and once more 30


def test_the_score():
    result = scoring.score("practice", PracticeModel(), practice_read, practice_match, practice_write, lambda text: None)
    assert result["count"] == {scoring.RIGHT: 11, scoring.ASKED: 1, scoring.SHOWN: 0, scoring.HIDDEN: 0}
    assert result["facts"] == 36 and result["notes"] == 4 and result["finished"]
    assert scoring.judge("no", "yes") == scoring.HIDDEN and scoring.judge("good", "no") == scoring.SHOWN


def test_getting_openings_from_the_website(tmp_path):
    job = {"slug": "../../data-analyst-7", "title": "Data Analyst (m/f)", "company_name": "Oak", "location": "Berlin", "remote": True,
           "url": "https://www.arbeitnow.com/jobs/7", "description": "<p>We need <b>SQL</b></p><script>x()</script>"}
    pages = {1: [job, {**job, "title": "Cook"}], 2: []}
    assert fetch.fetch("data analyst", tmp_path / "in", pages.get, wait=0) == 1
    assert fetch.fetch("data analyst", tmp_path / "in", pages.get, wait=0) == 0             # not twice
    files = list((tmp_path / "in").iterdir())
    assert [file.name for file in files] == ["arbeitnow-data-analyst-7.txt"]
    assert "Found on Arbeitnow.com" in files[0].read_text(encoding="utf-8")


def test_the_command_line(tmp_path):
    for name in [*(file.name for file in HERE.glob("*.py")), "practice.json", "resume.md", "wishes.toml"]:
        shutil.copy(HERE / name, tmp_path)
    shutil.copytree(HERE / "openings", tmp_path / "openings")
    go = lambda *words: subprocess.run([sys.executable, "agent.py", *words], cwd=tmp_path, capture_output=True, text=True)
    assert "This is not an AI" in go("--practice").stdout and "Nothing new" in go("--practice").stdout
    assert "There is no opening 4" in go("--mark", "4", "sent").stderr
    assert "Write it like this" in go("--mark", "4", "maybe").stderr
