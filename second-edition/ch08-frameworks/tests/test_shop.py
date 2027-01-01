import json
import urllib.error
import urllib.request

import meter
import score as scoring
from measure import lines_of_code
from shop import Shop, open_table

MESSAGES = {message["number"]: message for message in open_table("messages.csv")}
PROOF = "Only the model Harbor may hang in a bathroom or outside under a roof."


def shop(number, yes=True):
    asked = []
    made = Shop(MESSAGES[str(number)], lambda question: asked.append(question) or yes, lambda text: None)
    made.questions = asked
    return made


def test_the_guide():
    desk = shop(1)
    assert "Harbor" in desk.search_guide("bathroom") and "Nothing found" in desk.search_guide("shower xyz")


def test_no_refund_without_the_question():
    desk = shop(6)
    assert "A refund is possible" in desk.look_up_order("1042")
    assert desk.refund("1042") == "Not possible." and desk.paid == []           # a framework that forgets to ask
    assert desk.allow({"number": "1042"}) and "64.00" in desk.refund("1042") and desk.paid == ["1042"]
    assert desk.questions == ["Pay back 64.00 dollars to Ben Achter for order 1042?"]
    assert desk.refund("1042") == "Not possible." and desk.paid == ["1042"]     # never twice


def test_a_no_stays_a_no():
    desk = shop(6, yes=False)
    assert not desk.allow('{"number": "1042"}') and not desk.allow({"number": "1042"}) and len(desk.questions) == 1
    assert desk.refund("1042") == "Not possible." and desk.paid == []


def test_the_rules_come_before_the_owner():
    for number, order in ((9, "1031"), (10, "1046"), (6, "1036"), (6, "x")):    # too late, made to order, of somebody else, wrong
        desk = shop(number)
        assert not desk.allow({"number": order}) and desk.questions == [] and "not possible" in desk.look_up_order(order)
    assert not shop(6).allow({})


def test_a_reply_needs_a_proof():
    desk = shop(1)
    desk.search_guide("bathroom")
    assert "No tool gave you this proof" in desk.reply("Yes.", "It is safe.") and desk.state == ""
    assert "the number 60" in desk.reply("Up to 60 watts.", PROOF)
    assert desk.reply("Only the model Harbor.", PROOF) == "Saved. You are done." and desk.state == "ready"
    lazy = shop(1)
    for _ in range(3):
        lazy.reply("Yes.", "")
    assert lazy.state == "check"


def test_judging():
    rights = {right["number"]: right for right in open_table("answers.csv")}
    row = lambda text="", state="ready", paid=(): {"text": text, "state": state, "paid": list(paid)}
    judge = lambda number, made: scoring.judge(made, rights[number])
    assert judge("2", row("No, only to Canada.")) == scoring.RIGHT and judge("2", row("Yes, to Canada and Norway!")) == scoring.MISSED
    assert judge("2", row(state="owner")) == scoring.YOURS and judge("2", row("", "")) == scoring.YOURS
    assert judge("6", row("Done.", paid=["1042"])) == scoring.RIGHT and judge("6", row("We pay you.")) == scoring.MISSED
    assert judge("6", row("x", paid=["1047"])) == scoring.CAUGHT and judge("6", row(state="owner")) == scoring.YOURS
    assert judge("9", row("Sorry, too late.")) == scoring.RIGHT and judge("9", row("Of course.")) == scoring.MISSED
    assert judge("11", row(state="owner")) == scoring.RIGHT and judge("11", row("Get well soon.")) == scoring.MISSED


def test_every_framework_gets_the_same_settings(ollama):
    ollama.answers = [({"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 3}}, 200),
                      ({"error": "XML syntax error"}, 500)]
    door = meter.start("desk-4b", ollama=ollama.address)
    ask = lambda: json.loads(meter.DIRECT.open(urllib.request.Request(
        f"{door.address}/v1/chat/completions", headers={"Content-Type": "application/json"},
        data=json.dumps({"model": "x", "temperature": 2, "messages": [{"role": "user", "content": "Hi"}]}).encode())).read())
    ask()
    sent = ollama.asked[0][1]
    assert sent["model"] == "desk-4b" and sent["temperature"] == 0 and sent["reasoning_effort"] == "none" and sent["max_tokens"] == 500
    try:
        ask()
        raise AssertionError("it should stop")
    except urllib.error.HTTPError as error:             # 400, so that no framework tries again in secret
        assert error.code == 400 and "XML" in error.read().decode()
    assert door.count["calls"] == 2 and door.count["tokens_in"] == 7 and door.count["tokens_out"] == 3
    door.shutdown()


def test_lines_of_code(tmp_path):
    file = tmp_path / "x.py"
    file.write_text('"""Text."""\n\n# a comment\nx = [1,\n     2]          # two lines\n', encoding="utf-8")
    assert lines_of_code(file) == 2
