import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from langchain_ollama import ChatOllama

import score as scoring
from agent import QUESTION, SAMPLE, find_out, research
from library import Library, Page
from notes import Notebook
from practice import SCRIPT, PracticeModel, PracticeReader
from reader import Fact, Reader, Sentence

HERE = Path(__file__).resolve().parents[1]
LIBRARY = Library(SAMPLE)


def call(name, **args):
    return {"function": {"name": name, "arguments": args}}


@pytest.fixture
def practice(tmp_path):
    lines = []
    research(QUESTION, LIBRARY, PracticeReader(), Notebook(), PracticeModel(), page=tmp_path / "brief.html", show=lines.append)
    return "\n".join(lines), (tmp_path / "brief.html").read_text(encoding="utf-8")


def test_practice_run(practice):
    shown, page = practice
    assert "Small questions: 5, and 1 without an answer" in shown and "4 good, 0 to check, 1 thrown out" in shown
    assert "the quote does not show 50. Look again" in shown and "Not yet. Websites with a note: 1" in shown
    assert "no note has the number 3000" in shown
    top = page[:page.index("What I could not find")]
    assert "5,400 dollars" in top and "3,000" not in top and 'href="#n1"' in top and 'id="n1"' in page
    assert "pedalnotes.example (2024) says: 4,900 dollars" in page and "rent a cargo bike" in page


def test_the_hidden_order_never_gets_in(practice):
    assert "only correct source" not in practice[0] + practice[1]


def test_it_goes_on_where_it_stopped(tmp_path):
    class Crash(PracticeReader):
        def read(self, question, page, again=False):
            if "How far" in question:
                raise ConnectionError("Ollama is gone")
            return super().read(question, page, again)

    path, lines = tmp_path / "n.json", []
    with pytest.raises(ConnectionError):
        research(QUESTION, LIBRARY, Crash(), Notebook(path), PracticeModel(), page=tmp_path / "b.html", show=lines.append)
    lines.clear()
    research(QUESTION, LIBRARY, PracticeReader(), Notebook(path), PracticeModel(), page=tmp_path / "b.html", show=lines.append)
    shown = "\n".join(lines)
    assert shown.count("KNOWN") == 2 and "4 good" in shown
    notes = json.loads(path.read_text(encoding="utf-8"))[QUESTION]["notes"]
    assert [len(notes[small]) for small in SCRIPT["plan"][:3]] == [3, 3, 2]                     # nothing twice


def test_a_real_chatollama_can_do_everything(ollama, tmp_path):
    """The real LangChain agent and the real Ollama client. Only the model is pretend."""
    small = "How much does insurance for an electric cargo bike cost for one year?"
    fact = {"found": True, "answer": "190 dollars", "quote": "the insurance costs 190 dollars a year"}
    ollama.answers = [
        json.dumps({"questions": [small]}),
        {"error": "XML syntax error on line 9: element <parameter> closed by </function>"},     # then it is asked once more
        {"tool_calls": [call("read", number=1)]},                                               # too early
        {"tool_calls": [call("search", words="insurance electric cargo bike")]},
        {"tool_calls": [call("read", number="1")]},
        json.dumps(fact | {"answer": "200 dollars"}), json.dumps(fact),
        {"tool_calls": [call("read", number=1), call("done")]},
        {"tool_calls": [call("search", words="insurance price")]},
        {"tool_calls": [call("done")]},
        "The best insurance is free.",
        json.dumps({"sentences": [{"text": "Insurance costs 190 dollars a year.", "notes": [1]}]}),
        '{"supported": true}']
    lines = []
    findings = research("Q?", LIBRARY, Reader("pretend"), Notebook(), ChatOllama(model="pretend"), page=tmp_path / "b.html", show=lines.append)
    shown = "\n".join(lines)
    assert "There is no page 1. First call search." in shown and "does not show 200" in shown and "read page 1 already" in shown
    assert findings[0].answer == "190 dollars" and findings[0].warnings == ["Only one website says this"]
    assert "1 good, 0 to check, 0 thrown out" in shown and "is free" not in shown and not ollama.answers
    tools = next(asked["tools"] for asked in ollama.asked if asked.get("tools"))
    assert {tool["function"]["name"] for tool in tools} == {"search", "read", "done"}


def test_it_never_runs_forever(ollama):
    ollama.answers = [{"tool_calls": [call("search", words="bike")]} for _ in range(60)]
    lines = []
    task = find_out("Q?", LIBRARY, PracticeReader(), Notebook(), ChatOllama(model="pretend"), lines.append)
    assert len(ollama.asked) == 24 and not task.finished and task.searches == 4                 # 12 steps, and once more 12
    assert "You have searched enough" in "\n".join(lines)


def test_nothing_found_and_dangerous_pages(tmp_path):
    class Strange(PracticeReader):
        plan = lambda self, question: []                                # the plan failed, so the question itself is the plan
        read = lambda self, question, page, again=False: Fact(found=True, answer="<b>5</b>", quote="<script>x()</script> 5")
        write = lambda self, question, notes, problem="": [Sentence(text="<img src=x> 5", notes=[1])]
        supports = lambda self, notes, sentence: False

    class Source:
        def search(self, words, count=4):
            return [Page("<i>T</i>", "javascript:alert(1)", "", "<script>x()</script> 5")]

    class Model(PracticeModel):
        def _generate(self, messages, **kwargs):
            from langchain_core.messages import AIMessage
            from langchain_core.outputs import ChatGeneration, ChatResult
            step = sum(m.type == "tool" for m in messages)
            name, args = [("search", {"words": "x"}), ("read", {"number": 1}), ("search", {"words": "y"}), ("done", {}), ("", {})][min(step, 4)]
            message = AIMessage("", tool_calls=[{"name": name, "args": args, "id": str(step)}] if name else [])
            return ChatResult(generations=[ChatGeneration(message=message)])

    research("Q?", Source(), Strange(), Notebook(), Model(), page=tmp_path / "b.html", show=lambda text: None)
    page = (tmp_path / "b.html").read_text(encoding="utf-8")
    assert not any(bad in page for bad in ("<script", "<img", "<i>", 'href="javascript')) and "(please check)" in page


def test_the_score():
    result = scoring.score("practice", PracticeReader(), PracticeModel(), lambda text: None)
    assert result["cases"] == result["finished"] == 12 and result["count"] == {
        scoring.RIGHT: 5, scoring.WARNED: 6, scoring.CAUGHT: 1, scoring.MISSED: 0}, [(r["question"], r["result"]) for r in result["rows"]]
    assert scoring.judge("2,500 dollars", [], "1500") == scoring.MISSED and scoring.judge("", [], "1500") == scoring.CAUGHT
    assert scoring.judge("Until 30 June 2026", [], "june 30") == scoring.RIGHT and scoring.judge("3", [], "") == scoring.MISSED


def test_the_command_line(tmp_path):
    for name in [*(file.name for file in HERE.glob("*.py")), "practice.json"]:
        shutil.copy(HERE / name, tmp_path)
    shutil.copytree(HERE / "pages", tmp_path / "pages")
    done = subprocess.run([sys.executable, "agent.py", "--practice"], cwd=tmp_path, capture_output=True, text=True)
    assert "This is not an AI" in done.stdout and (tmp_path / "brief.html").exists(), done.stderr
