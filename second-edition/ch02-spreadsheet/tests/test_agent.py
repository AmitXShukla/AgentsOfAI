import csv
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from langchain_ollama import ChatOllama
from openpyxl import load_workbook

import ollama as ollama_library
import score as scoring
from agent import QUESTIONS, about, ask
from names import SMALL
from practice import PracticeModel, practice_second
from save import write_excel
from second import second_count

HERE = Path(__file__).resolve().parents[1]


def call(name, **args):
    return {"tool_calls": [{"function": {"name": name, "arguments": args}}]}


@pytest.fixture
def table():
    return scoring.sample_table()


@pytest.fixture
def practice(table, tmp_path):
    lines = []
    done = [(question, *ask(question, table, PracticeModel(), practice_second, lines.append)) for question in QUESTIONS]
    write_excel(tmp_path / "answers.xlsx", done, table)
    return "\n".join(lines), tmp_path / "answers.xlsx"


def test_practice_run(practice):
    shown, _ = practice
    assert "Did you mean: Larkfoot Cafe, Larkfoot Clinic?" in shown
    assert "Larkfoot Clinic: 1,175" in shown and "Tallow Lane School: 1,859.40" in shown
    assert "NOT SURE  85" in shown and "the second count says 33" in shown and "The table can't tell" in shown


def test_every_counted_row_is_in_the_excel_file(practice):
    book = load_workbook(practice[1], data_only=True)
    assert book.sheetnames == ["Answers", "Question 1", "Question 2", "Question 3"]
    assert book["Answers"]["B4"].value == "Not sure:\n85"
    cells = [[cell for cell in row] for row in book["Question 1"].iter_rows(values_only=True)]
    assert sum(str(row[0]).startswith("February, row") for row in cells) == 10       # 9 counted, 1 not
    assert any("half day?" in str(row) for row in cells)


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice is not installed")
def test_excel_adds_up_to_the_same(practice, tmp_path):
    book = load_workbook(practice[1])
    book.active = 3
    for name in ("Answers", "Question 1", "Question 2"):
        del book[name]
    book.save(tmp_path / "again.xlsx")
    subprocess.run(["soffice", f"-env:UserInstallation=file://{tmp_path}/lo", "--headless", "--convert-to", "csv",
                    "--outdir", tmp_path, tmp_path / "again.xlsx"], check=True, capture_output=True, timeout=120)
    rows = list(csv.reader(open(tmp_path / "again.csv", encoding="utf-8")))
    assert next(row for row in rows if row[0] == "Sum of these rows")[5] in ("85", "85.00")


def test_a_real_chatollama_can_drive_the_tools(ollama, table):
    """The real LangChain agent and the real Ollama client. Only the model is pretend."""
    ollama.answers = [
        call("calculate", work="total", column="hours"),                                    # not a word we know
        call("calculate", work="sum", column="hours", where="person = 'Bobby'", per=None),   # not a name we know
        call("calculate", work="sum", column="hours", where="person = 'Bob' AND month = '2026-03'", per=""),
        "Bob worked one million hours.",
        '```json\n{"needs": "hours", "possible": true, "work": "sum", "column": "hours", '
        '"where": "person = \'Bob\' AND month = \'2026-03\'", "per": ""}\n```']
    lines = []
    second = lambda question, table: second_count(question, table, about(table))
    answer, check = ask("How many hours did Bob work in March?", table, ChatOllama(model="pretend"), second, lines.append)
    assert answer.results == [("", 33.0)] and check == []
    assert "one million" not in "\n".join(lines)                    # the model never gets to say the number
    assert {tool["function"]["name"] for tool in ollama.asked[0]["tools"]} == {"calculate", "cannot_answer"}
    rules = ollama.asked[0]["messages"][0]["content"]
    assert "Nettle & Finch Books" in rules and "{" not in rules
    assert ollama.asked[-1]["model"] == SMALL and not ollama.asked[-1].get("tools")


def test_a_model_that_forgets_the_tools_gets_one_more_chance(ollama, table):
    ollama.answers = ["It is 33 hours.", call("calculate", work="count", column=""), "Done."]
    answer, _ = ask("How many jobs?", table, ChatOllama(model="pretend"), lambda *_: None, lambda _: None)
    assert answer.results[0][1] == 148
    ollama.answers = ["It is 33 hours.", "I said 33."]
    answer, check = ask("How many jobs?", table, ChatOllama(model="pretend"), lambda *_: None, lambda _: None)
    assert answer is None and check


def test_a_broken_tool_call_does_not_stop_the_program(ollama, table):
    ollama.answers = [{"error": "XML syntax error on line 9: element <parameter> closed by </function>"},
                      call("cannot_answer", reason="no idea"), "Done."]
    answer, _ = ask("How old is Bob?", table, ChatOllama(model="pretend"), lambda *_: None, lambda _: None)
    assert answer.no_answer == "no idea"
    ollama.answers = [{"error": "model requires more system memory (9.1 GiB) than is available"}]
    with pytest.raises(ollama_library.ResponseError, match="memory"):
        ask("How old is Bob?", table, ChatOllama(model="pretend"), lambda *_: None, lambda _: None)


def test_it_never_runs_forever(ollama, table):
    ollama.answers = [call("calculate", work="sum", column="age") for _ in range(60)]
    ask("How old is Bob?", table, ChatOllama(model="pretend"), lambda *_: None, lambda _: None)
    assert len(ollama.asked) == 16                                  # 8 steps, and once more 8


def test_the_score_from_start_to_end(table, tmp_path):
    """A pretend model that can't do much. The score must still be honest."""
    result = scoring.score("pretend:1b", PracticeModelWithOneIdea(), lambda question, table: table.count("count", ""),
                           lambda column, one, other: True, lambda text: None)
    assert result["cases"] == 20 and sum(result["count"].values()) == 20
    assert result["count"][scoring.RIGHT] == 0 and result["count"][scoring.MISSED] == 20
    assert result["names"]["of"] == 13 and result["names"]["right"] == 11
    assert json.loads(scoring.save(result, tmp_path).read_text())["model"] == "pretend:1b"


class PracticeModelWithOneIdea(PracticeModel):
    def _generate(self, messages, **kwargs):
        from langchain_core.messages import AIMessage
        from langchain_core.outputs import ChatGeneration, ChatResult
        first = not any(m.type == "tool" for m in messages)
        calls = [{"name": "calculate", "args": {"work": "count", "column": ""}, "id": "1"}] if first else []
        return ChatResult(generations=[ChatGeneration(message=AIMessage("", tool_calls=calls))])


def test_the_command_line(tmp_path):
    done = subprocess.run([sys.executable, "agent.py", "--practice", "--save-as", tmp_path / "a.xlsx"], cwd=HERE,
                          capture_output=True, text=True, check=True)
    assert "This is not an AI" in done.stdout and (tmp_path / "a.xlsx").exists()
