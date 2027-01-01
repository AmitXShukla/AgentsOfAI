import json
import time

import pytest
from langchain_ollama import ChatOllama

from agent import REQUEST, run
from practice import PracticeModel, practice_read
from shoebox import Shoebox


def call(name, **args):
    return {"function": {"name": name, "arguments": args}}


@pytest.fixture
def practice(receipts, tmp_path):
    lines = []
    box = Shoebox(receipts, practice_read, tmp_path / "report.xlsx")
    run(REQUEST, box, PracticeModel(), lines.append)
    return box, "\n".join(lines)


def test_practice_run_from_start_to_end(practice):
    box, shown = practice
    assert "921.96 USD and 17.97 CAD" in box.summary
    assert "Please check:  2" in shown and "Left out:      2" in shown
    assert box.save_as.exists()


def test_the_report_waits_for_the_second_look(receipts, tmp_path):
    box = Shoebox(receipts, practice_read, tmp_path / "report.xlsx")
    days = dict(first_day="2026-03-09", last_day="2026-03-12")
    assert box.write_report("Trip", **days).startswith("Not yet")
    box.read_receipts()
    assert "[7, 8]" in box.write_report("Trip", **days)
    assert not box.save_as.exists()


def test_a_real_chatollama_can_drive_the_tools(ollama, receipts, tmp_path):
    """The real LangChain agent and the real Ollama client. Only the model is pretend."""
    ollama.answers = [
        {"tool_calls": [call("read_receipts")]},
        {"tool_calls": [call("write_report", title="Trip", first_day="2026-03-09", last_day="2026-03-12")]},
        # everything in one go: the report must still wait for the slow second looks
        {"tool_calls": [call("look_again", number=7), call("look_again", number=8),
                        call("leave_out", number=9, reason="a gift"),
                        call("write_report", title="Trip", first_day="2026-03-09", last_day="2026-03-12")]},
        "The total is one million dollars.",
    ]

    def slow_read(photo, closer=False):
        time.sleep(0.2 if closer else 0)
        return practice_read(photo, closer)

    lines = []
    box = Shoebox(receipts, slow_read, tmp_path / "report.xlsx")
    run(REQUEST, box, ChatOllama(model="pretend", temperature=0), lines.append)
    shown = "\n".join(lines)
    assert "Not yet" in shown                           # the tool said no, and the agent went on
    assert "921.96 USD" in box.summary                  # the gift was out before the report was written
    assert "one million" not in shown                   # the model never gets to say the total
    names = {tool["function"]["name"] for tool in ollama.asked[0]["tools"]}
    assert names == {"read_receipts", "look_again", "leave_out", "write_report"}
    number = json.dumps(ollama.asked[0]["tools"])
    assert "amount" not in number                       # no tool takes an amount


def test_a_wrong_date_goes_back_to_the_model(ollama, receipts, tmp_path):
    ollama.answers = [{"tool_calls": [call("read_receipts")]},
                      {"tool_calls": [call("write_report", title="Trip", first_day="March 9", last_day="?")]},
                      "I give up.", "I still give up."]
    lines = []
    run(REQUEST, Shoebox(receipts, practice_read, tmp_path / "r.xlsx"), ChatOllama(model="pretend"), lines.append)
    assert "stopped before it wrote the report" in lines[-1]


def test_it_never_runs_forever(ollama, receipts, tmp_path):
    ollama.answers = [{"tool_calls": [call("look_again", number=99)]} for _ in range(60)]
    run(REQUEST, Shoebox(receipts, practice_read, tmp_path / "r.xlsx"), ChatOllama(model="pretend"), lambda _: None)
    assert len(ollama.asked) == 50                      # 25 steps, and once more 25


def test_a_broken_tool_call_does_not_stop_the_program(ollama, receipts, tmp_path):
    days = dict(title="Trip", first_day="2026-03-09", last_day="2026-03-12")
    ollama.answers = [{"tool_calls": [call("read_receipts")]},
                      {"error": "XML syntax error on line 9: element <parameter> closed by </function>"},
                      {"tool_calls": [call("look_again", number=7), call("look_again", number=8)]},
                      {"tool_calls": [call("write_report", **days)]}, "Done."]
    box = Shoebox(receipts, practice_read, tmp_path / "r.xlsx")
    run(REQUEST, box, ChatOllama(model="pretend"), lambda _: None)
    assert "Saved as" in box.summary
