import csv

import pytest

import names
from names import ask_same, find_names, fix_names, save_names
from practice import practice_same
from score import right_names
from start import make_recipe
from tidy import open_recipe, tidy


def test_the_sample_is_messy_in_eight_places():
    rows, skipped = tidy(open_recipe())
    assert len(rows) == 149
    found = {row.place: row.says() for row in rows if row.problems}
    assert found == {
        "Jan, row 22": "looks like a copy of Jan, row 21",
        "Jan, row 37": "hours says 75, and that can't be right",
        "February, row 16": 'hours says "half day?"',
        "February, row 36": 'rate says "as last time"',
        "March new, row 14": 'day says "13/45/2026"',
        "March new, row 15": "day is not known",                # the day above it can't be read
        "March new, row 26": 'hours says "half day?"',
        "March new, row 45": "customer is empty"}
    assert len(skipped) == 6 and sum("total" in text.lower() for _, _, text in skipped) == 5


def test_a_csv_file_works_too(tmp_path):
    (tmp_path / "a.csv").write_text("My list,,\nWho,Hours,Paid\nAnn,2h30,yes\nAnn,x,no\nTotal,9,\n", encoding="utf-8")
    recipe = {"file": tmp_path / "a.csv", "columns": {"who": {"kind": "name", "called": ["Who"]},
              "hours": {"kind": "hours", "called": ["hours"]}, "paid": {"kind": "yes_no", "called": ["Paid"]}}}
    rows, skipped = tidy(recipe)
    assert [row.values["hours"] for row in rows] == [2.5, None] and len(skipped) == 1


def test_every_spelling_gets_the_right_name(tmp_path):
    recipe = open_recipe() | {"names_file": tmp_path / "names.csv"}
    known = fix_names(tidy(recipe)[0], recipe, practice_same, lambda text: None)
    assert known == right_names()


def test_your_correction_wins_and_nobody_is_asked_twice(tmp_path):
    recipe = open_recipe() | {"names_file": tmp_path / "names.csv"}
    known = fix_names(tidy(recipe)[0], recipe, practice_same, lambda text: None)
    known["customer", "Larkfoot Clinic"] = "The Clinic"
    save_names(known, recipe["names_file"])

    def nobody(*names):
        raise AssertionError("asked again")

    rows, _ = tidy(recipe)
    fix_names(rows, recipe, nobody)
    assert "The Clinic" in {row.values["customer"] for row in rows}


def test_capital_letters_and_accents_need_no_model():
    def nobody(*names):
        raise AssertionError("asked")
    assert find_names(["Café One", "cafe one", "CAFE ONE.", "Café One"], "x", nobody) == dict.fromkeys(
        ["Café One", "cafe one", "CAFE ONE."], "Café One")


def test_no_clear_answer_keeps_two_names_apart(ollama):
    ollama.answers = ['{"why": "one letter", "same": true}', "They look the same to me.", '{"why": "Cafe']
    assert ask_same("customer", "A", "B") is True
    assert ask_same("customer", "A", "B") is False and ask_same("customer", "A", "B") is False
    assert ollama.asked[0]["think"] is False and ollama.asked[0]["options"]["num_predict"] == 200


def test_a_first_recipe_for_your_own_file(tmp_path):
    (tmp_path / "my.csv").write_text('Day,Shop "A",Price\nMarch 3,Oak,$4.50\nMarch 4,Oak,5\nMarch 5,Elm,"1,200"\nMarch 5,Elm,7\n',
                                     encoding="utf-8")
    (tmp_path / "my.toml").write_text(make_recipe(tmp_path / "my.csv"), encoding="utf-8")
    recipe = open_recipe(tmp_path / "my.toml")
    assert {name: about["kind"] for name, about in recipe["columns"].items()} == {
        "day": "date", "shop_a": "name", "price": "number"}
    assert sum(row.values["price"] for row in tidy(recipe)[0]) == 1216.5


def test_start_understands_the_sample():
    kinds = make_recipe(open_recipe()["file"])
    assert 'called = ["Client"]' in kinds and 'called = ["Hrs"]' in kinds


def test_clear_messages(ollama, monkeypatch):
    monkeypatch.setattr(names.ollama, "list", names.ollama.Client().list)
    with pytest.raises(SystemExit, match="ollama pull"):
        names.check_model(names.SMALL)
    monkeypatch.setattr(names.ollama, "list", names.ollama.Client("http://127.0.0.1:9").list)
    with pytest.raises(SystemExit, match="not running"):
        names.check_model(names.SMALL)
