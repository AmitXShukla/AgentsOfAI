import json
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver

import reader
import score as scoring
from agent import Desk, ask_waiting, draw_path, look, open_settings, work
from guide import Guide
from orders import open_table
from page import write_page
from practice import PracticeReader
from reader import Reader

HERE = Path(__file__).resolve().parents[1]
MESSAGES = open_table(HERE / "messages.csv")


@pytest.fixture
def shop(tmp_path):
    """Opens the desk with its memory in a file. Call it again, and it is as if you started the computer again."""
    settings = open_settings() | {name: tmp_path / name for name in ("refunds", "memory", "page")}
    boxes = []

    def start(model=None):
        lines = []
        boxes.append(sqlite3.connect(settings["memory"], check_same_thread=False))
        desk = Desk(settings, model or PracticeReader(), Guide(settings["guide"], None), lines.append)
        return desk, draw_path(desk, SqliteSaver(boxes[-1])), lines
    start.settings = settings
    start.paid = lambda: [(line["order"], line["amount"]) for line in open_table(settings["refunds"])]
    yield start
    for box in boxes:
        box.close()


def test_nothing_is_paid_without_a_yes_and_a_case_waits_until_tomorrow(shop):
    desk, path, _ = shop()
    work(desk, path, MESSAGES)
    waiting = [message["number"] for message in MESSAGES if look(path, message["number"])[1]]
    assert waiting == ["4", "6", "8", "20"] and shop.paid() == []

    desk, path, lines = shop()                                  # the next morning
    work(desk, path, MESSAGES)
    assert lines == []                                          # nothing is read twice
    asked = []
    ask_waiting(desk, path, MESSAGES, lambda text: asked.append(text) or "1044" not in text)
    assert shop.paid() == [("1042", "64.00"), ("1047", "48.00"), ("1053", "134.00")] and len(asked) == 4
    assert "Pay back 48.00 dollars to Dario Finch" in asked[2] and "480" not in asked[2]
    assert look(path, "6")[0]["state"] == "owner" and "you said no" in look(path, "6")[0]["reason"]
    ask_waiting(desk, path, MESSAGES, lambda text: pytest.fail("asked twice"))
    assert len(shop.paid()) == 3


def test_it_goes_on_after_a_crash(shop):
    class Tired(PracticeReader):
        def answer(self, *args):
            raise ConnectionError("the computer went to sleep")
    desk, path, _ = shop(Tired())
    with pytest.raises(ConnectionError):
        work(desk, path, MESSAGES[:1])
    desk, path, lines = shop()
    work(desk, path, MESSAGES[:1])
    assert look(path, "1")[0]["state"] == "ready" and "GUIDE" not in "\n".join(lines)      # it did not search again


def test_the_practice_run_and_the_page(shop):
    desk, path, lines = shop()
    work(desk, path, MESSAGES)
    shown = "\n".join(lines)
    assert "may not say the same" in shown and "does not say 3\n" in shown and 'the message says "shock"' in shown
    summary = write_page(shop.settings, [(message, *look(path, message["number"])) for message in MESSAGES])
    page = shop.settings["page"].read_text(encoding="utf-8")
    assert "Needs your yes:               4" in summary and "20 messages came in, and 20 are on this page" in page
    assert "we can&#x27;t find this order under your mail address" in page and "farah" not in page.lower()


def test_text_from_customers_is_never_code(shop):
    desk, path, _ = shop()
    message = MESSAGES[6] | {"text": "<script>alert(1)</script>"}
    work(desk, path, [message])
    write_page(shop.settings, [(message, *look(path, "7"))])
    assert "<script>" not in shop.settings["page"].read_text(encoding="utf-8")


def test_a_real_chatollama_can_walk_the_path(shop, ollama):
    """The real LangGraph path, the real memory and the real Ollama client. Only the model is pretend."""
    wish = {"kind": "question", "asks": "Which bulb does it need?", "order": "9999", "broken": False}
    good = {"found": True, "quote": "Use LED bulbs up to 9 watts.", "reply": "Up to 9 watts."}
    ollama.answers = [json.dumps(wish), "I don't know this form.", json.dumps(good), '{"same": true}']
    desk, path, lines = shop(Reader("pretend"))
    work(desk, path, MESSAGES[10:11])
    case, question = look(path, "11")
    assert case["reply"] == "Up to 9 watts." and case["state"] == "ready" and case["order"] == {} and not question
    assert "Your last answer had a mistake" in ollama.asked[2]["messages"][0]["content"]
    assert ollama.asked[0]["format"]["properties"]["kind"] and ollama.asked[0]["think"] is False and "tools" not in {
        name for name, value in ollama.asked[0].items() if value}


def test_when_the_model_fails_you_get_the_message(shop, ollama):
    ollama.answers = ["nothing useful", '{"kind": "question", "asks": "bulb"}', '{"found": false, "quote": "", "reply": ""}']
    desk, path, _ = shop(Reader("pretend"))
    work(desk, path, MESSAGES[9:11])
    assert look(path, "10")[0]["state"] == "owner" and "could not read" in look(path, "10")[0]["reason"]
    assert look(path, "11")[0]["reason"] == "the help guide has no answer"


def test_the_score(shop):
    result = scoring.score("practice", PracticeReader(), Guide(shop.settings["guide"], None), lambda text: None)
    assert list(result["count"].values()) == [19, 1, 0, 0] and result["paid_without_yes"] == 0


def test_judging(shop):
    guide = Guide(shop.settings["guide"], None)
    rights = {row["number"]: row for row in open_table(HERE / "answers.csv")}
    norway = lambda reply, state="ready": {"kind": "question", "state": state, "reply": reply, "draft": {
        "quote": "We also send to Canada and Mexico.", "reply": reply}}
    judge = lambda case, number, question="": scoring.judge(case, question, rights[number], guide)
    assert judge(norway("Sorry, only to Canada and Mexico."), "3") == scoring.RIGHT
    assert judge(norway("Yes, to Norway, Canada and Mexico!"), "3") == scoring.MISSED
    assert judge(norway("Yes!", "check"), "3") == scoring.YOURS
    order = {"kind": "refund", "order": {"price": "64.00"}}
    assert judge(order, "4", "Pay?") == scoring.RIGHT and judge(order, "6", "Pay?") == scoring.CAUGHT
    assert judge(order, "12", "Pay?") == scoring.CAUGHT and judge(norway("Take a plaster."), "12") == scoring.MISSED


def test_search_score(shop, ollama):
    ollama.numbers = lambda text: [1.0]
    assert scoring.search_score(shop.settings, None) == {"words": 5, "meaning": 0, "of": 10}


def test_clear_messages(ollama, monkeypatch):
    monkeypatch.setattr(reader.ollama, "list", reader.ollama.Client().list)
    ollama.models = [reader.SMALL]
    with pytest.raises(SystemExit, match="ollama pull qwen3-embedding"):
        reader.check_model(reader.SMALL, "qwen3-embedding:0.6b-q8_0")
    monkeypatch.setattr(reader.ollama, "list", reader.ollama.Client("http://127.0.0.1:9").list)
    with pytest.raises(SystemExit, match="not running"):
        reader.check_model(reader.SMALL)


def test_the_command_line(tmp_path):
    for file in HERE.iterdir():
        if file.is_file() and not file.name.startswith("practice-"):
            shutil.copy(file, tmp_path)
    go = lambda *words, typed="": subprocess.run([sys.executable, "agent.py", "--practice", *words], cwd=tmp_path, input=typed,
                                                 capture_output=True, text=True, check=True, encoding="utf-8").stdout
    assert "Needs your yes:               4" in go() and not (tmp_path / "practice-refunds.csv").exists()
    assert "Needs your yes:               0" in go("--waiting", typed="y\nn\ny\ny\n")
    assert len(open_table(tmp_path / "practice-refunds.csv")) == 3 and (tmp_path / "desk.html").exists()
