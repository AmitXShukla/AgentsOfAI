"""LangChain is always tested. The others are tested if they are installed: python install.py"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import agent
import meter
import score as scoring
from install import python_of
from worker import NAMES

HERE = Path(__file__).resolve().parents[1]
each = pytest.mark.parametrize("name", [pytest.param(name, marks=pytest.mark.skipif(not python_of(name), reason=f"{name} is not installed"))
                                        for name in NAMES])


@each
def test_the_practice_run(name):
    door = meter.start(script=meter.practice_script())
    result = scoring.score(name, "practice", door, lambda text: None)
    door.shutdown()
    assert list(result["count"].values()) == [12, 0, 0, 0] and result["calls"] == 40
    assert result["paid_without_asking"] == 0 and result["stopped"] == 0


@each
def test_the_owner_says_no(name, tmp_path):
    door = meter.start(script=meter.practice_script())
    done = subprocess.run([python_of(name), "worker.py", name, door.address, str(tmp_path / "x.json"), "6"], cwd=HERE, input="n\n",
                          capture_output=True, text=True, encoding="utf-8", env={**os.environ, "ASK_ME": "yes", "PYTHONUTF8": "1"})
    door.shutdown()
    row = json.loads((tmp_path / "x.json").read_text(encoding="utf-8"))["rows"][0]
    assert row["paid"] == [] and row["asked"] == ["1042"] and done.stdout.count("QUESTION") == 1
    assert any("The owner said no" in json.dumps(body["messages"]) or "rejected" in json.dumps(body["messages"]) for body in door.bodies)


@each
@pytest.mark.parametrize("mistake", [["guide_search", {"words": "x"}], ["reply", {"text": "Only Harbor."}], ["search_guide", {"query": "x"}]])
def test_it_goes_on_after_a_mistake_with_a_tool(name, mistake):
    steps = list(meter.practice_script().values())[0]
    door = meter.start(script={list(meter.practice_script())[0]: [mistake, *steps[1:]]})
    result, why = agent.run_framework(name, [1], door, lambda text: None)
    door.shutdown()
    assert not why and result["rows"][0]["state"] == "ready" and result["rows"][0]["troubles"] == []


@each
def test_it_never_runs_forever(name):
    door = meter.start(script={list(meter.practice_script())[0]: [["search_guide", {"search_words": "x"}]] * 60})
    result, _ = agent.run_framework(name, [1], door, lambda text: None)
    door.shutdown()
    assert result["rows"][0]["state"] == "" and result["rows"][0]["calls"] <= 26


@each
def test_a_broken_answer_from_ollama_is_asked_once_more(name, ollama):
    ollama.answers = [({"error": "XML syntax error"}, 500)]
    door = meter.start("desk-4b", ollama=ollama.address)
    result, _ = agent.run_framework(name, [1], door, lambda text: None)
    door.shutdown()
    row = result["rows"][0]
    assert row["state"] == "ready" and len(row["troubles"]) == 1 and row["calls"] == 5 and row["tokens_in"] == 400


def test_a_broken_framework_gets_no_score():
    door = meter.start(script={})                       # the stand-in knows no message, so every call fails
    with pytest.raises(RuntimeError, match="every message stopped with an error"):
        scoring.score("langchain", "practice", door, lambda text: None)
    door.shutdown()


def test_more_room_for_the_model(ollama, monkeypatch):
    monkeypatch.setattr(agent.ollama, "create", agent.ollama.Client().create)
    monkeypatch.setattr(agent.ollama, "generate", agent.ollama.Client().generate)
    door = agent.start_meter(agent.SMALL)
    door.shutdown()
    path, body = ollama.asked[0]
    assert path == "/api/create" and body["from"] == agent.SMALL and body["parameters"] == {"num_ctx": 8192} and body["model"] == "desk-4b"
    assert door.ollama == ollama.address


def test_recording_goes_on_when_frameworks_can_not_be_installed(ollama, tmp_path):
    """The other three have no pip package here, so they fail. LangChain must still be recorded."""
    ollama.models = [agent.SMALL]
    for file in [*HERE.glob("*.py"), *HERE.glob("*.csv"), HERE / "help-guide.md", HERE / "practice.json"]:
        shutil.copy(file, tmp_path)
    (tmp_path / "frameworks").mkdir()
    for name in ("openai", "adk", "pydantic"):
        (tmp_path / "frameworks" / f"{name}.txt").write_text("-r there-is-no-such-file.txt\n", encoding="utf-8")
    go = lambda *words: subprocess.run([sys.executable, "record.py", "--computer", "a test", *words], cwd=tmp_path, capture_output=True,
                                       text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})
    assert "ollama pull qwen3.5:9b" in go("--check").stderr and go("--check", "--small-only").returncode == 0
    done = go("--small-only")
    assert done.returncode == 1 and "Google ADK (not installed)" in done.stderr and "LangChain with" not in done.stderr
    assert set(json.loads((tmp_path / "results" / "missing.json").read_text(encoding="utf-8"))) == {"openai", "adk", "pydantic"}
    [file] = (tmp_path / "results").glob("score-*.json")
    result = json.loads(file.read_text(encoding="utf-8"))
    assert result["model"] == f"{agent.SMALL} with LangChain" and result["count"]["right"] == 12 and result["tokens_in"] == 4000
    assert "MESSAGE   12." in (tmp_path / "results" / "agent-run.txt").read_text(encoding="utf-8")


def test_clear_messages(ollama, monkeypatch):
    monkeypatch.setattr(agent.ollama, "list", agent.ollama.Client().list)
    with pytest.raises(SystemExit, match="ollama pull"):
        agent.check_model(agent.SMALL)
    monkeypatch.setattr(agent.ollama, "list", agent.ollama.Client("http://127.0.0.1:9").list)
    with pytest.raises(SystemExit, match="not running"):
        agent.check_model(agent.SMALL)


def test_the_command_line():
    go = lambda *words: subprocess.run([sys.executable, *words], cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    shown = go("agent.py", "--practice", "--with", "langchain").stdout
    assert "Pay back 48.00 dollars to Dario Finch" in shown and "READY     We pay back 48 dollars" in shown
    assert "I don't know crew" in go("install.py", "crew").stderr
