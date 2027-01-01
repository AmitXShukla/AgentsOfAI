"""Reads a messy spreadsheet and makes one clean table. What it can't read goes on a list.

python tidy.py                         the sample, work_log.xlsx
python tidy.py --table my_sheet.toml   your own
"""
import argparse
import csv
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import load_workbook

from cells import read_day, read_hours, read_number, read_text, read_yes_no

SAMPLE = Path(__file__).parent / "work_log.toml"
TOTAL = re.compile(r"^\W*(sub|grand )?-?total\b|\btotal\W*$", re.I)    # "Total", "Subtotal", "Week 2 total:"
KINDS = {"date", "number", "hours", "yes_no", "name", "text"}


@dataclass
class Row:
    sheet: str
    number: int                                         # the row number that you see in Excel
    typed: dict                                         # what the person typed
    values: dict                                        # what we understood
    problems: dict = field(default_factory=dict)        # column -> what is wrong with it

    @property
    def place(self):
        return f"{self.sheet}, row {self.number}"

    def says(self, columns=None):
        """The problems in words. With columns, only the problems that matter for these columns."""
        return "; ".join(text for name, text in self.problems.items()
                         if columns is None or name in columns or name == "whole row")


def open_recipe(path=SAMPLE):
    path = Path(path)
    recipe = tomllib.loads(path.read_text(encoding="utf-8"))
    for name, column in recipe["columns"].items():
        if column["kind"] not in KINDS:
            raise SystemExit(f"{path}: the column '{name}' has the kind '{column['kind']}'. Use one of {sorted(KINDS)}.")
    recipe["file"] = path.parent / recipe["file"]
    recipe["names_file"] = path.with_name(path.stem + "_names.csv")
    return recipe


def open_sheets(path):
    """Every sheet as a list of rows. A CSV file has one sheet."""
    if Path(path).suffix.lower() == ".csv":
        with open(path, encoding="utf-8-sig", newline="") as file:
            return {Path(path).stem: list(csv.reader(file))}
    book = load_workbook(path, data_only=True)          # data_only: the results, not the formulas
    return {sheet.title: list(sheet.iter_rows(values_only=True)) for sheet in book.worksheets}


def is_empty(cell):
    return cell is None or str(cell).strip() in ("", "-", "–")


def find_header(rows, columns):
    """The header is the first row that holds at least half of our column names."""
    wanted = {called.lower(): name for name, column in columns.items() for called in column["called"]}
    for number, row in enumerate(rows):
        found = {wanted[text]: place for place, cell in enumerate(row)
                 if (text := read_text(cell).lower()) in wanted}
        if len(found) >= max(2, len(columns) / 2):
            return number, found
    return None, {}


def read_cell(cell, column, recipe):
    kind = column["kind"]
    if kind == "date":
        return read_day(cell, recipe.get("year"), recipe.get("day_first", False))
    return {"number": read_number, "hours": read_hours, "yes_no": read_yes_no}.get(kind, read_text)(cell)


def read_row(row, above, recipe):
    """Fill in row.values. Every cell becomes a value, or a problem. Never a guess."""
    for name, column in recipe["columns"].items():
        cell, value = row.typed.get(name), None
        if is_empty(cell):
            if column.get("empty") == "same as above":
                value = above.get(name)
                if value is None:
                    row.problems[name] = f"{name} is not known"
            elif "empty" in column:
                value = column["empty"]
            elif column["kind"] != "text":
                row.problems[name] = f"{name} is empty"
        else:
            value = read_cell(cell, column, recipe)
            if value is None:
                row.problems[name] = f'{name} says "{cell}"'
            elif not column.get("smallest", value) <= value <= column.get("largest", value):
                row.problems[name] = f"{name} says {cell}, and that can't be right"
                value = None
        row.values[name] = value


def tidy(recipe):
    """Give back the rows, and the lines that we skipped."""
    rows, skipped, seen = [], [], {}
    for sheet, lines in open_sheets(recipe["file"]).items():
        header, places = find_header(lines, recipe["columns"])
        if header is None:
            skipped.append((sheet, 1, "the whole sheet: no header found"))
            continue
        above = {}
        for number, line in enumerate(lines[header + 1:], start=header + 2):
            filled = [str(cell) for cell in line if not is_empty(cell)]
            if not filled:
                continue
            if any(TOTAL.search(text) for text in filled) or len(filled) < 3:
                skipped.append((sheet, number, " | ".join(filled)))     # a total or a note, not a job
                continue
            row = Row(sheet, number, {name: line[place] for name, place in places.items()}, {})
            read_row(row, above, recipe)
            above = row.values
            same = tuple(row.values.values())
            if same in seen and not row.problems:
                row.problems["whole row"] = f"looks like a copy of {seen[same]}"
            seen.setdefault(same, row.place)
            rows.append(row)
    return rows, skipped


if __name__ == "__main__":
    words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    words.add_argument("--table", default=SAMPLE)
    rows, skipped = tidy(open_recipe(words.parse_args().table))
    check = [row for row in rows if row.problems]
    print(f"{len(rows) - len(check)} rows are ready.\n\n{len(check)} rows need a person:")
    print("\n".join(f"  {row.place}: {row.says()}" for row in check))
    print(f"\n{len(skipped)} lines are not rows, so they were skipped:")
    print("\n".join(f"  {sheet}, row {number}: {text}" for sheet, number, text in skipped))
