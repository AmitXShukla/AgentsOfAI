import csv
import json
import shutil
import subprocess

import pytest
from openpyxl import load_workbook

import score as scoring
from agent import REQUEST, run
from practice import READINGS, PracticeModel, practice_read
from shoebox import Shoebox


@pytest.fixture
def report(receipts, tmp_path):
    run(REQUEST, Shoebox(receipts, practice_read, tmp_path / "report.xlsx"), PracticeModel(), lambda _: None)
    return tmp_path / "report.xlsx"


def test_sheets(report):
    book = load_workbook(report, data_only=True)
    assert book.sheetnames == ["Report", "Please check", "Left out"]
    totals = {(r[4], r[5]): r[6] for r in book["Report"].iter_rows(values_only=True) if r[4]}
    assert totals["All", "USD"] == 921.96 and totals["All", "CAD"] == 17.97
    assert totals["Meals", "USD"] == round(12.46 + 74 + 55.04, 2)
    assert [r[1] for r in book["Left out"].iter_rows(min_row=2, values_only=True)] == ["outside the dates", "a personal gift"]
    assert len(book["Please check"]._images) == 2


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice is not installed")
def test_excel_formulas_give_the_same_totals(report, tmp_path):
    """Let a spreadsheet program do the adding again, and compare."""
    book = load_workbook(report)                        # drops the stored results, keeps the formulas
    book.save(tmp_path / "again.xlsx")
    subprocess.run(["soffice", "--headless", "--convert-to", "csv", "--outdir", tmp_path, tmp_path / "again.xlsx"],
                   check=True, capture_output=True, timeout=120)
    rows = list(csv.reader(open(tmp_path / "again.csv", encoding="utf-8")))
    totals = {(r[4], r[5]): r[6] for r in rows if len(r) > 6}
    assert totals["All", "USD"] == "921.96" and totals["All", "CAD"] == "17.97"


def test_the_answers_fit_the_practice_readings(receipts):
    with open(receipts / "answers.csv", encoding="utf-8") as file:
        answers = {row["photo"]: row for row in csv.DictReader(file)}
    assert set(answers) == set(READINGS) == {p.name for p in receipts.glob("*.jpg")}


def test_scoring_tells_four_results_apart(receipts, tmp_path):
    def read(photo, closer=False, model=None):
        if photo.name == "IMG_2121.jpg":                # wrong currency, and nothing notices
            return practice_read(photo).model_copy(update={"currency": "USD"})
        if photo.name == "IMG_2114.jpg":                # everything right, but a wrong tax
            return practice_read(photo).model_copy(update={"tax": 9.0})
        if photo.name == "IMG_2101.jpg":
            return None
        return practice_read(photo, closer)

    result = scoring.score(receipts, "pretend:1b", read, lambda _: None)
    assert result["count"] == {scoring.RIGHT: 8, scoring.ASKED: 2, scoring.CAUGHT: 1, scoring.MISSED: 1}
    saved = json.loads(scoring.save(result, tmp_path).read_text())
    assert saved["model"] == "pretend:1b"
