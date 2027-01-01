import json
from pathlib import Path

import pytest

import score as scoring
from second import Plan, doubts, follow
from table import Answer

EMPTY = {"needs": "", "possible": True, "work": "sum", "column": "", "where": "", "per": ""}
PLANS = json.loads((Path(__file__).parent / "right_plans.json").read_text())


@pytest.fixture(scope="module")
def table():
    return scoring.sample_table()


def test_the_right_plans_give_the_right_answers(table):
    """The answers in questions.csv come from the clean data, before anybody made a mess of it."""
    import csv
    with open(Path(scoring.__file__).parent / "questions.csv", encoding="utf-8") as file:
        questions = list(csv.DictReader(file))
    assert len(questions) == len(PLANS) == 20
    for expected, plan in zip(questions, PLANS):
        answer = follow(Plan(**{**EMPTY, **plan}), table)
        assert scoring.is_right(answer, expected), (expected, answer and answer.results[:2])


@pytest.mark.parametrize("inputs, hint", [
    (dict(work="sum", column="hours", where="customer = 'Larkfoot'"), "Did you mean: Larkfoot Cafe, Larkfoot Clinic?"),
    (dict(work="sum", column="hours", where="customer = 'Penyhill bakery'"), "Pennyhill Street Bakery"),
    (dict(work="sum", column="hours", where="month = 'March'"), "months as 2026-03"),
    (dict(work="sum", column="hours", where="month = 3"), "Months look like"),
    (dict(work="sum", column="hours", where="client = 'Bob'"), "The columns are: day, person, customer"),
    (dict(work="sum", column="customer", where=""), "must be one of: hours, rate, parts, amount"),
    (dict(work="sum", column="hours", where="", per="client"), "per must be one of"),
    (dict(work="sum", column="hours", where="month = '2026-04'"), "No rows match"),
    (dict(work="sum", column="hours", where="hours > 1); DROP TABLE data; --"), "Not yet"),
    (dict(work="count", column="", where="id IN (SELECT 1 FROM read_csv('/etc/passwd'))"), "Not yet")])
def test_the_tool_says_no_and_helps(table, inputs, hint):
    table.answer = None
    said = table.calculate(**inputs)
    assert said.startswith("Not yet") and hint in said
    assert table.answer is None


def test_words_that_mean_nothing(table):
    assert table.calculate("count", "", "None", "null") == table.calculate("count", "", "", "")
    assert table.calculate("sum", "hours", "WHERE person = 'bob';") == table.calculate("sum", "hours", "person = 'Bob'")


def test_only_problems_that_matter_count(table):
    hours = table.count("sum", "hours", "month = '2026-02'")
    money = table.count("sum", "amount", "month = '2026-02'")
    february = lambda answer: [row.number for row, _ in answer.doubtful if row.sheet == "February"]
    assert february(hours) == [16]
    assert february(money) == [16, 36]                                    # money needs the rate too


def test_a_missing_value_is_never_quiet(table):
    """Row 14 of March has no day. It may be in March, so the answer must say so."""
    march = table.count("sum", "hours", "month = '2026-03'")
    assert {row.place for row, _ in march.doubtful} == {"March new, row 14", "March new, row 15", "March new, row 26"}


def test_two_counts(table):
    bob = table.count("sum", "hours", "person = 'Bob'")
    march = table.count("sum", "hours", "person = 'Bob' AND month = '2026-03'")
    assert doubts(march, march) == []
    assert "the second count says 33" in doubts(bob, march)[0]
    assert "can't tell" in doubts(march, Answer("", no_answer="no idea"))[0]
    assert "the second count says 33" in doubts(Answer("", no_answer="no idea"), march)[0]
    assert "did not work" in doubts(march, None)[0]
    assert doubts(None, march) == ["the agent found no answer"]


def test_scoring_tells_four_results_apart(table):
    bob = table.count("sum", "hours", "person = 'Bob' AND month = '2026-03'")
    right, wrong = {"answer": "", "number": "33"}, {"answer": "", "number": "34"}
    assert scoring.judge(bob, [], right) == scoring.RIGHT
    assert scoring.judge(bob, ["look"], right) == scoring.ASKED
    assert scoring.judge(bob, ["look"], wrong) == scoring.CAUGHT
    assert scoring.judge(bob, [], wrong) == scoring.MISSED
    assert scoring.judge(None, ["the agent found no answer"], right) == scoring.CAUGHT
    assert scoring.judge(bob, [], {"answer": "can't tell", "number": ""}) == scoring.MISSED
