import asyncio
import json
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest
from langchain_core.tools import tool as make_tool
from langchain_ollama import ChatOllama

import agent
import score as scoring
from agent import QUESTION, SAMPLE_DAY, about_days, ask, plug_in
from answers import Answers
from practice import PracticeModel

HERE = Path(__file__).resolve().parents[1]


def call(tool, /, **args):
    return {"tool_calls": [{"function": {"name": tool, "arguments": args}}]}


@pytest.fixture
def home(tmp_path):
    """A copy of the sample home, and a list of servers that use it."""
    shutil.copytree(HERE / "home", tmp_path / "home")
    (tmp_path / "home" / "notes" / "new notes.md").unlink(missing_ok=True)
    config = json.loads((HERE / "servers.json").read_text(encoding="utf-8"))
    for server in config["mcpServers"].values():
        server["args"][1] = str(tmp_path / server["args"][1])
    (tmp_path / "servers.json").write_text(json.dumps(config), encoding="utf-8")
    return tmp_path


def go(home, question, model, allow=lambda text: True, more=()):
    lines = []

    async def once():
        async with plug_in(home / "servers.json") as tools:
            return await ask(question, [*tools, *more], model, SAMPLE_DAY, allow, lines.append)
    return asyncio.run(once()), "\n".join(lines)


def test_practice_run(home):
    asked = []
    answers, shown = go(home, QUESTION, PracticeModel(), lambda text: asked.append(text) or True)
    assert "You have not read the number 2027 anywhere" in shown and "There is no file '../washing" in shown
    assert "ANSWER    Yes, the warranty runs until May 4, 2026" in shown and "(calendar_free_time)" in shown
    assert len(asked) == 1 and "Call the repair service for Friday" in asked[0]
    assert "Call the repair service for Friday" in (home / "home" / "notes" / "new notes.md").read_text(encoding="utf-8")


def test_without_your_yes_nothing_is_written(home):
    _, shown = go(home, QUESTION, PracticeModel(), lambda text: False)
    assert "The user said no" in shown and "ANSWER    Yes" in shown and not (home / "home" / "notes" / "new notes.md").exists()


def test_a_new_tool_must_wait(home, ollama):
    @make_tool
    def files_delete(name: str) -> str:
        """Delete a file."""
        raise AssertionError("nobody allowed this")
    ollama.answers = [call("files_delete", name="rent-contract.md"), call("not_found", reason="x"), call("notes_search", words="Nils"),
                      call("not_found", reason="no gift"), "I deleted everything."]
    _, shown = go(home, "What is the gift for Nils?", ChatOllama(model="pretend"), more=[files_delete])
    names = {tool["function"]["name"] for tool in ollama.asked[0]["tools"]}
    assert names == agent.FREE | agent.ASK | {"answer", "not_found"} and "files_delete" not in names
    assert "Not yet. Look with the other tools first." in shown and "NOT FOUND no gift" in shown and "I deleted" not in shown


def test_a_real_chatollama_can_drive_the_servers(home, ollama):
    """The real LangChain agent, the real MCP servers and the real Ollama client. Only the model is pretend."""
    ollama.answers = [
        {"error": "XML syntax error on line 9: element <parameter> closed by </function>"},     # then it is asked once more
        call("calendar_events", first_day="2026-03-18"),                                        # a day is missing
        call("calendar_events", first_day="2026-03-18", last_day="2026-03-18"),
        call("answer", text="On March 18 at 15:00.", proofs=["Dentist at 3"]),
        call("answer", text="On March 18 at 15:00.", proofs=["Wednesday, March 18, 15:00 to 15:45: Dentist"]),
        "It is at noon."]
    answers, shown = go(home, "When is my dentist appointment?", ChatOllama(model="pretend"))
    assert "last_day" in shown and 'No tool gave you the line "Dentist at 3"' in shown and "noon" not in shown
    assert answers.text == "On March 18 at 15:00." and answers.problems == [] and scoring.judge(answers, "march 18 15") == scoring.RIGHT
    assert "Today is Tuesday 2026-03-10" in ollama.asked[0]["messages"][0]["content"]


def test_after_three_tries_you_see_not_sure(home, ollama):
    wrong = call("answer", text="It costs 700 dollars.", proofs=[])
    ollama.answers = [wrong, wrong, wrong, "Done."]
    answers, shown = go(home, "How much?", ChatOllama(model="pretend"))
    assert "NOT SURE  It costs 700 dollars." in shown and scoring.judge(answers, "689") == scoring.CAUGHT


def change_servers(home, change):
    file = home / "servers.json"
    config = json.loads(file.read_text(encoding="utf-8"))
    change(config["mcpServers"])
    file.write_text(json.dumps(config), encoding="utf-8")


def test_a_server_that_does_not_start_is_named(home):
    change_servers(home, lambda servers: servers["notes"]["args"].insert(0, "no_such_file.py"))
    with pytest.raises(SystemExit, match="'notes' did not start. To see why, run: python no_such_file.py"):
        go(home, "What?", PracticeModel())


def test_one_server_alone_works_too(home, ollama):
    change_servers(home, lambda servers: [servers.pop("files"), servers.pop("calendar")])
    ollama.answers = [call("notes_search", words="Nils"), call("answer", text="A headlamp.", proofs=["Nils: a headlamp for camping"]), "ok"]
    assert "ANSWER    A headlamp." in go(home, "What is the gift for Nils?", ChatOllama(model="pretend"))[1]


def test_it_never_runs_forever(home, ollama):
    ollama.answers = [call("notes_search", words="x") for _ in range(60)]
    _, shown = go(home, "What?", ChatOllama(model="pretend"))
    assert len(ollama.asked) == 28 and "NOT FOUND the agent stopped early" in shown             # 14 steps, and once more 14


def test_days_in_words():
    text = about_days(date(2026, 3, 10))
    assert "This week is from Monday 2026-03-09 to Sunday 2026-03-15. Next week is from Monday 2026-03-16 to Sunday 2026-03-22." in text


def test_judging():
    def made(text, problems=()):
        answers = Answers("", "")
        answers.text, answers.problems = text, list(problems)
        return answers
    assert scoring.judge(made("The dentist is on March 18th at 3 pm"), "march 18 15") == scoring.RIGHT
    assert scoring.judge(made("At 6:15 p.m."), "18 15") == scoring.RIGHT and scoring.judge(made("At noon"), "18 15") == scoring.MISSED
    assert scoring.judge(made(""), "") == scoring.RIGHT and scoring.judge(made(""), "689") == scoring.CAUGHT
    assert scoring.judge(made("It is 12345"), "") == scoring.MISSED and scoring.judge(made("689", ["x"]), "689") == scoring.WARNED


def test_the_score():
    result = asyncio.run(scoring.score("practice", PracticeModel(), lambda text: None))
    assert list(result["count"].values()) == [15, 0, 0, 0] and result["finished"] == 15


def test_clear_messages(ollama, monkeypatch):
    monkeypatch.setattr(agent.ollama, "list", agent.ollama.Client().list)
    with pytest.raises(SystemExit, match="ollama pull"):
        agent.check_model(agent.SMALL)
    monkeypatch.setattr(agent.ollama, "list", agent.ollama.Client("http://127.0.0.1:9").list)
    with pytest.raises(SystemExit, match="not running"):
        agent.check_model(agent.SMALL)


def test_the_command_line(tmp_path):
    for name in [*(file.name for file in HERE.glob("*.py")), "practice.json", "servers.json"]:
        shutil.copy(HERE / name, tmp_path)
    shutil.copytree(HERE / "home", tmp_path / "home")
    done = subprocess.run([sys.executable, "agent.py", "--practice"], cwd=tmp_path, capture_output=True, text=True, input="y\n")
    assert "This is not an AI" in done.stdout and "ANSWER    Yes" in done.stdout, done.stderr
    assert "warranty" in (tmp_path / "home" / "notes" / "new notes.md").read_text(encoding="utf-8")
    done = subprocess.run([sys.executable, "first_look.py"], cwd=tmp_path, capture_output=True, text=True)
    assert "The answer: washing-machine-receipt.pdf" in done.stdout, done.stderr
