"""Makes a first recipe for your own spreadsheet. Python looks at it and guesses. You correct it.

python start.py my_sheet.xlsx
"""
import sys
from datetime import date, datetime
from pathlib import Path

from cells import read_day, read_hours, read_number, read_text, read_yes_no
from tidy import is_empty, open_sheets

EXTRA = {"date": 'empty = "same as above"         # if you type it once, then leave it out. If not, delete this line\n'}


def guess_header(rows):
    """The first row with three or more words, and something under it."""
    for number, row in enumerate(rows[:30]):
        words = [cell for cell in row if isinstance(cell, str) and not is_empty(cell)]
        if len(words) >= 3 and any(not is_empty(cell) for line in rows[number + 1:number + 4] for cell in line):
            return number
    return None


def guess_kind(cells):
    """The first kind that fits nearly all the cells."""
    def fits(read):
        return sum(read(cell) is not None for cell in cells) >= 0.8 * len(cells)

    if fits(lambda cell: read_day(cell, 2000)):
        return "date"
    if fits(read_number):
        return "number"
    if fits(read_hours):
        return "hours"
    if fits(read_yes_no):
        return "yes_no"
    return "name" if len({read_text(cell).lower() for cell in cells}) <= len(cells) / 2 else "text"


def make_recipe(path):
    columns = {}
    for rows in open_sheets(path).values():
        header = guess_header(rows)
        if header is None:
            continue
        for place, title in enumerate(rows[header]):
            if not is_empty(title):
                under = [line[place] for line in rows[header + 1:] if place < len(line) and not is_empty(line[place])]
                columns.setdefault(read_text(title), []).extend(under)
    parts = [f'file = "{Path(path).name}"\none_row = "one ..."                # finish this: what is one row?\n'
             f"year = {date.today().year}                     # for dates without a year\n"
             "day_first = false               # true if 3/2 means the 3rd of February\n"]
    used = set()
    for title, cells in columns.items():
        name = "_".join("".join(c if c.isalnum() else " " for c in title.lower()).split()) or "column"
        while name in used:
            name += "_2"
        used.add(name)
        kind = guess_kind(cells) if cells else "text"
        seen = ", ".join(read_text(c.date() if isinstance(c, datetime) else c) for c in cells[:3])
        title = title.replace("\\", "\\\\").replace('"', '\\"')
        parts.append(f'[columns.{name}]                # for example: {seen}\nkind = "{kind}"\ncalled = ["{title}"]\n' + EXTRA.get(kind, ""))
    return "\n".join(parts)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Give me one file, for example: python start.py my_sheet.xlsx")
    recipe = Path(sys.argv[1]).with_suffix(".toml")
    if recipe.exists():
        raise SystemExit(f"{recipe} is already there. Rename it or delete it first.")
    recipe.write_text(make_recipe(sys.argv[1]), encoding="utf-8")
    print(f"I wrote {recipe}. Open it, correct it, then run:\n  python tidy.py --table {recipe}\n  python agent.py --table {recipe}")
