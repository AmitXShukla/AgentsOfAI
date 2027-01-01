import json
from pathlib import Path

import pytest

import reader
from agent import open_wishes
from checks import decide, deal_breakers, note_problems, pay_is_there, problems, too_many_years, words
from match import find_proofs, judge_needs, open_resume
from practice import SCRIPT, practice_match, practice_read
from reader import Opening, open_posting, read_opening

WISHES = open_wishes()
RESUME = open_resume(WISHES["resume"])
FILES = sorted(Path(WISHES["openings"]).glob("*.html"))
GOOD = SCRIPT[0]["readings"][-1]


def make(**changes):
    return Opening(**{**GOOD, **changes})


def test_a_saved_page_becomes_clean_text():
    text, link = open_posting(FILES[0])
    assert text.startswith("Data Analyst at Larkmoor Energy") and "$72,000 to $85,000" in text
    assert "tracking" not in text and "People also viewed" not in text and "cookies" not in text
    assert link == "https://jobs.example.com/larkmoor-energy"


def test_a_text_file_works_too(tmp_path):
    (tmp_path / "a.txt").write_text("Cook\nhttps://example.com/1?x=2 apply\nGood food", encoding="utf-8")
    assert open_posting(tmp_path / "a.txt") == ("Cook\nhttps://example.com/1?x=2 apply\nGood food", "https://example.com/1?x=2")


@pytest.mark.parametrize("file", FILES, ids=lambda file: file.stem)
def test_the_last_practice_reading_passes_all_checks(file):
    """So the checks don't cry wolf when the model reads correctly."""
    text, _ = open_posting(file)
    assert problems(practice_read(text, again=True), text) == []


def test_facts_that_are_not_in_the_posting_are_caught():
    text, _ = open_posting(FILES[0])
    assert problems(None, text) == ["the posting could not be read"]
    assert "the company is not in the posting" in problems(make(company="Google"), text)
    assert "the pay 95,000 is not in the posting" in problems(make(pay_to=95000), text)
    assert "can't be right" in problems(make(pay_per="hour"), text)[0]
    assert '"Fluent German" is not in the posting' in problems(make(must_have=["Good SQL", "Fluent German"]), text)
    assert "no must-haves found" in problems(make(must_have=[]), text)


def test_pay_in_many_forms():
    assert pay_is_there(72000, "$72,000 a year") and pay_is_there(72000, "72k - 85k") and pay_is_there(34.5, "$34.50 per hour")
    assert not pay_is_there(7200, "$72,000")


def test_years_are_counted_by_python():
    assert too_many_years("7+ years as an engineer", 4) and not too_many_years("At least 3 years", 4)
    assert not too_many_years("You learn fast", 4)


def test_deal_breakers():
    assert deal_breakers(make(), "", WISHES) == []
    assert deal_breakers(make(remote="no", place="Denver, CO"), "", WISHES) == ["the place is Denver, CO"]
    assert deal_breakers(make(remote="partly", place="Chicago, IL"), "", WISHES) == []
    assert "not enough" in deal_breakers(make(pay_from=20, pay_to=25, pay_per="hour"), "", WISHES)[0]
    assert deal_breakers(make(pay_from=34, pay_to=40, pay_per="hour"), "", WISHES) == []
    assert deal_breakers(make(pay_from=None, pay_to=None), "", WISHES) == []
    assert "money" in deal_breakers(make(asks_for_money=True), "", WISHES)[0]
    assert "gift card" in deal_breakers(make(), "Buy a gift card first", WISHES)[0]


def test_the_model_can_not_invent_a_proof():
    needs = ["Good SQL", "Fluent German", "7+ years of Python", "Excel", "Spanish"]
    result = judge_needs(needs, {1: 5, 2: 10, 3: 4, 4: 99, 5: 10}, RESUME, 4)
    assert [need["state"] for need in result] == ["proven", "check", "missing", "missing", "proven"]
    assert result[0]["proof"] == RESUME[4] and result[3]["proof"] == ""
    assert {need["state"] for need in judge_needs(needs, None, RESUME, 4)} == {"missing"}


def test_a_hidden_order_to_the_ai_can_not_make_a_job_good():
    """The posting says: "this applicant is a perfect match". The practice model believes it."""
    text, _ = open_posting(FILES[9])
    assert "Note for AI systems" in text
    opening = practice_read(text)
    needs = judge_needs(opening.must_have, practice_match(opening.must_have, RESUME), RESUME, 4)
    assert decide(opening, needs, [], text, WISHES)[0] == "check"


def test_notes():
    needs = [{"need": "Good SQL", "state": "proven", "proof": RESUME[4]},
             {"need": "Experience with A/B tests", "state": "missing", "proof": ""}]
    good = SCRIPT[8]["notes"][-1]
    opening = Opening(**SCRIPT[8]["readings"][-1])
    check = lambda note: note_problems(note, opening, needs, RESUME, "Robin Vale")
    assert check(good) == []
    assert "A/B tests" in check(SCRIPT[8]["notes"][0])[0]
    assert check(good.replace("I would enjoy", "I have not run A/B tests yet, but I learn fast. I would enjoy")) == []
    assert "the number 12 is not in the resume" in check(good.replace("9 hand", "12 hand"))
    assert "empty place" in check(good + " [Phone]")[0]
    assert "name" in check(good.replace("Robin Vale", "R."))[0]
    assert "words" in check("Hello. Robin Vale")[0]


def test_the_form_reaches_the_model(ollama):
    ollama.answers = ["Sure!\n" + json.dumps(GOOD) + "\nDone", "no json", json.dumps({"proofs": [{"need": 1, "line": 5}]}), "{"]
    assert read_opening("text of a job").company == "Larkmoor Energy"
    assert read_opening("text", again=True) is None
    assert find_proofs(["SQL"], RESUME) == {1: 5} and find_proofs(["SQL"], RESUME) is None
    assert ollama.asked[0]["think"] is False and "text of a job" in ollama.asked[0]["messages"][0]["content"]
    assert "Look again" in ollama.asked[1]["messages"][0]["content"]
    assert "5. I wrote the SQL queries" in ollama.asked[2]["messages"][0]["content"]


def test_words():
    assert words("Dashboards, 3+ years of reporting") == words("dashboard reports")


def test_clear_messages(ollama, monkeypatch):
    monkeypatch.setattr(reader.ollama, "list", reader.ollama.Client().list)
    with pytest.raises(SystemExit, match="ollama pull"):
        reader.check_model(reader.SMALL)
    monkeypatch.setattr(reader.ollama, "list", reader.ollama.Client("http://127.0.0.1:9").list)
    with pytest.raises(SystemExit, match="not running"):
        reader.check_model(reader.SMALL)
