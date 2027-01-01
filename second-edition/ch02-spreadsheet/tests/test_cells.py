from datetime import date, datetime, time

import pytest

from cells import read_day, read_hours, read_number, read_yes_no, show


@pytest.mark.parametrize("cell, value", [
    (45, 45), ("$45", 45), ("45/h", 45), ("45 USD", 45), ("$1,250.50", 1250.5), ("12,5", 12.5), ("1,250", 1250),
    ("-8.20", -8.2), ("as last time", None), ("1.2.3", None), ("4 or 5", None), ("12,5,3", None)])
def test_numbers(cell, value):
    assert read_number(cell) == value


@pytest.mark.parametrize("cell, value", [
    (2.5, 2.5), ("2,5", 2.5), ("2h30", 2.5), ("2h 30m", 2.5), ("1:30", 1.5), (time(1, 30), 1.5), ("45 min", 0.75),
    ("1 1/2", 1.5), ("1/2", 0.5), ("2½", 2.5), ("2 hrs", 2), ("3 h", 3), ("half day?", None), ("1:75", None), ("?", None)])
def test_hours(cell, value):
    assert read_hours(cell) == value


@pytest.mark.parametrize("cell", [
    datetime(2026, 3, 5), "2026-03-05", "March 5", "Mar 5, 2026", "5 March", "5 Mar 2026", "Thu 5 March", "3/5/2026", "3/5"])
def test_days(cell):
    assert read_day(cell, 2026) == date(2026, 3, 5)


def test_days_in_other_countries_and_wrong_days():
    assert read_day("3/5/2026", day_first=True) == date(2026, 5, 3)
    assert read_day("13/45/2026") is None and read_day("next week", 2026) is None and read_day("March 5") is None


def test_yes_no_and_show():
    assert [read_yes_no(cell) for cell in ("Y", "x", "No", "maybe")] == ["yes", "yes", "no", None]
    assert [show(value) for value in (54.0, 1234.5, "a")] == ["54", "1,234.50", "a"]
