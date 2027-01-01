from datetime import date

import pytest

import guide as guide_file
from agent import open_settings
from checks import DANGER, PROMISE, problems
from guide import Guide, close, cut
from orders import Orders, open_table
from reader import Answer


@pytest.fixture
def settings(tmp_path):
    return open_settings() | {"refunds": tmp_path / "refunds.csv"}


def test_the_pdf_becomes_13_parts(settings):
    guide = Guide(settings["guide"], None)
    assert len(guide.parts) == 13 and guide.parts[3].title == "Returns" and guide.parts[12].page == 2
    assert guide.parts[3].text.startswith("You can send a lamp back within 30 days")


def test_other_guides(tmp_path):
    file = tmp_path / "guide.md"
    file.write_text("# Our shop\n\n## Returns\nYou have 14 days.\n\n## Bulbs\nE14.\n", encoding="utf-8")
    assert [(part.title, part.text) for part in Guide(file, None).parts] == [("Returns", "You have 14 days."), ("Bulbs", "E14.")]
    pieces = cut(["word " * 250, "more"])
    assert [(part.title, len(part.text.split())) for part in pieces] == [("Page 1", 120), ("Page 1", 120), ("Page 1", 10), ("Page 2", 1)]


def test_search_by_words(settings):
    guide = Guide(settings["guide"], None)
    assert guide.search("How many watts can the bulb have?")[0].title == "Bulbs and power" and guide.search("¿Hola?") == []


def test_search_by_meaning_finds_what_words_miss(settings, ollama, monkeypatch):
    monkeypatch.setattr(guide_file.ollama, "embed", guide_file.ollama.Client().embed)
    meaning = {"water in the room": ("bathroom", "shower"), "far away": ("canada", "norway")}
    ollama.numbers = lambda text: [1.0 * any(word in text.lower() for word in group) for group in meaning.values()] + [0.1]
    guide = Guide(settings["guide"])
    question = "Is it safe to put one of your lamps over my shower?"
    assert "Bathroom and garden" not in [part.title for part in guide.by_words(question)[:2]]
    assert guide.by_meaning(question)[0].title == "Bathroom and garden"
    assert "Bathroom and garden" in [part.title for part in guide.search(question)] and len(guide.search(question)) <= 4


def test_close():
    assert close([1, 0], [2, 0]) == 1 and close([1, 0], [0, 1]) == 0 and close([0, 0], [1, 1]) == 0


@pytest.mark.parametrize("number, mail, broken, reason", [
    ("1042", "ben.achter@mail.example", False, ""),
    ("1031", "hugo.lindqvist@mail.example", False, "57 days"),
    ("1039", "milo.brandt@mail.example", False, "already paid back"),
    ("1046", "wanda@pell.example", False, "only for you"),
    ("1046", "wanda@pell.example", True, ""),                       # made to order, but it arrived broken
    ("1055", "otis.grant@mail.example", False, "not arrived"),
])
def test_the_refund_rules(settings, number, mail, broken, reason):
    orders = Orders(settings)
    why_not = orders.why_not(orders.find(number, mail), broken)
    assert reason in why_not and bool(reason) == bool(why_not)


def test_the_last_day(settings):
    orders = Orders(settings)
    order = orders.find("1042", "ben.achter@mail.example")
    for day, allowed in ((date(2026, 3, 31), True), (date(2026, 4, 1), False)):
        settings["today"] = day
        assert (orders.why_not(order, False) == "") is allowed


def test_you_never_see_the_order_of_somebody_else(settings):
    orders = Orders(settings)
    assert orders.find("1036", "ivy.sato@mail.example") is None
    assert orders.find("", "BEN.achter@mail.example")["order"] == "1042"        # one order, so no number is needed
    assert orders.find("1036", "ben.achter@mail.example") is None               # a wrong number is not corrected quietly


def test_money_moves_only_once(settings):
    orders = Orders(settings)
    order = orders.find("1042", "ben.achter@mail.example")
    orders.pay_back(order)
    orders.pay_back(order)
    assert [line["amount"] for line in open_table(settings["refunds"])] == ["64.00"]
    assert "already paid back" in orders.why_not(order, False)


def test_checks(settings):
    parts = Guide(settings["guide"], None).parts
    look = lambda quote, reply, text="": problems(Answer(found=True, quote=quote, reply=reply), parts, {"text": text})
    good = "It takes 3 to 5 working days."
    assert look(good, "It takes 3 to 5 days.") == []
    assert look("It takes two days.", "Two days.") == ["the quote is not in the help guide"]
    assert look("", "Two days.") == ["the quote is not in the help guide"]
    assert look(good, "It takes 4 days.") == ["the help guide does not say 4"]
    assert look(good, "Your order 1055 takes 3 to 5 days.", "Where is 1055?") == []
    assert look(good, "Sorry! We will refund you.") == ["it promises money, and only you can do that"]
    assert look("We can't pay it out in money.", "Sorry, we can't pay it out.") == [] and look(good, " ") == ["there is no reply"]
    assert problems(None, parts, {"text": ""}) == ["the model did not fill in the form"]


def test_words_that_never_wait_for_an_ai():
    assert DANGER.search("It burned my hand") and DANGER.search("My LAWYER will write") and not DANGER.search("Which bulb do I need?")
    assert PROMISE.search("We pay you 20 dollars") and not PROMISE.search("You can send it back")
