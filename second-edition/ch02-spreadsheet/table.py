"""The table, and the agent's two tools. The model writes a small question. Python counts."""
import math
import re
from dataclasses import dataclass, field
from difflib import get_close_matches
from typing import Literal

import duckdb

from cells import show_results

Work = Literal["sum", "count", "average", "largest", "smallest"]
TYPES = {"date": "DATE", "number": "DOUBLE", "hours": "DOUBLE"}


@dataclass
class Answer:
    how: str
    results: list = field(default_factory=list)         # [(label, value)], the largest first
    used: list = field(default_factory=list)            # the rows that we counted
    doubtful: list = field(default_factory=list)        # [(row, problem)], rows that may belong here
    column: str = ""
    no_answer: str = ""


class NoRows(ValueError):
    """The condition is fine, but no row fits it."""


class Table:
    def __init__(self, rows, recipe):
        self.rows, self.recipe, self.answer = rows, recipe, None
        self.columns = dict(recipe["columns"])
        for name, about in list(self.columns.items()):
            if about["kind"] == "date":
                month = "month" if name == "day" else f"{name}_month"
                self.columns[month] = {"kind": "month", "from": name}
                for row in rows:
                    row.values[month] = row.values[name] and f"{row.values[name]:%Y-%m}"
        self.names = {name: sorted({row.values[name] for row in rows if row.values[name]})
                      for name, about in self.columns.items() if about["kind"] == "name"}
        self.fill_database()

    def fill_database(self):
        self.db = duckdb.connect(config={"enable_external_access": "false"})    # no files, no internet
        types = [f'"{name}" {TYPES.get(about["kind"], "VARCHAR COLLATE NOCASE")}'
                 for name, about in self.columns.items()]
        self.db.execute(f"CREATE TABLE data (id INTEGER, {', '.join(types)})")
        marks = ", ".join("?" * (len(types) + 1))
        for number, row in enumerate(self.rows):
            values = [row.values[name] for name in self.columns]
            self.db.execute(f"INSERT INTO data VALUES ({marks})", [number, *values])
        for name, about in self.recipe.get("extra", {}).items():
            for number, value in self.db.execute(f"SELECT id, {about['sum']} FROM data").fetchall():
                self.rows[number].values[name] = value
            self.db.execute(f'ALTER TABLE data ADD COLUMN "{name}" DOUBLE')
            self.db.execute(f'UPDATE data SET "{name}" = {about["sum"]}')
            self.columns[name] = {"kind": "number", **about}
        self.db.execute("SET lock_configuration = true")

    # ---- the two tools ----

    def calculate(self, work: Work, column: str, where: str = "", per: str = "") -> str:
        """Do one calculation. Python does the counting.
        work: sum, count, average, largest or smallest. count gives the number of rows.
        column: the column with the numbers.
        where: which rows, as an SQL condition. Leave it empty for all rows.
        per: a column name, to get one result for each. Leave it empty for one result."""
        try:
            answer = self.count(work, column, where, per)
        except ValueError as error:
            return f"Not yet. {error}"
        except duckdb.Error as error:
            return (f"Not yet. {str(error).split('LINE ')[0].strip()}\nThe columns are: {', '.join(self.columns)}. "
                    "Names go in single quotes. Months look like '2026-03'.")
        self.answer = answer
        return "\n".join([*show_results(answer.results, 12), f"({len(answer.used)} rows)"])

    def cannot_answer(self, reason: str) -> str:
        """Use this when the table does not hold what the question needs. Give a short reason."""
        self.answer = Answer(how="", no_answer=reason or "no reason given")
        return "Thank you. You are done."

    # ---- helpers, not tools ----

    def count(self, work, column, where="", per=""):
        """Find the rows, then calculate. Raises ValueError with a hint that helps the model."""
        where, per = clean(where), clean(per)
        where = re.sub(r"^where\s+", "", where, flags=re.I)
        numbers = [name for name, about in self.columns.items() if about["kind"] in ("number", "hours")]
        if work != "count" and column not in numbers:
            raise ValueError(f"The column must be one of: {', '.join(numbers)}.")
        if per and per not in self.columns:
            raise ValueError(f"per must be one of: {', '.join(self.columns)}. Or leave it empty.")
        self.check_names(where)

        needed = self.needed(f"{where} {column} {per}")
        used, doubtful = [], []
        for number, hit in self.find_rows(where):
            row = self.rows[number]
            if hit is False:
                continue
            if problem := row.says(needed):             # hit can be None: a value is missing, so we can't know
                doubtful.append((row, problem))
            elif hit:
                used.append(row)
        if not used:
            raise NoRows("No rows match. Correct the condition. If the table has nothing about this, "
                         "call cannot_answer.")

        groups = {}
        for row in used:
            groups.setdefault(row.values[per] if per else "", []).append(row.values.get(column))
        results = [(str(label) if label is not None else "(empty)", calculate(work, values))
                   for label, values in groups.items()]
        results.sort(key=lambda item: -item[1])
        how = ("number of rows" if work == "count" else f"{work} of {column}")
        how += (f" where {where}" if where else "") + (f", for each {per}" if per else "")
        return Answer(how, results, used, doubtful, column if work != "count" else "")

    def find_rows(self, where):
        """The model's condition runs here, in a database that can't touch anything else."""
        query = f"SELECT id, CAST((\n{where or 'true'}\n) AS BOOLEAN) FROM data ORDER BY id"
        if len(self.db.extract_statements(query)) != 1:
            raise ValueError("Give only a condition, such as hours > 2.")
        return self.db.execute(query).fetchall()

    def needed(self, text):
        """The columns that this calculation uses. A problem in another column does not matter."""
        words = set(re.findall(r"\w+", text.lower()))
        for name, about in self.columns.items():
            if name.lower() in words:
                words |= set(re.findall(r"\w+", about.get("sum", about.get("from", "")).lower()))
        return {name for name in self.columns if name.lower() in words}

    def check_names(self, where):
        """A wrong name would give a wrong answer, quietly. So we look at every name first."""
        texts = [name for name, about in self.columns.items() if about["kind"] in ("name", "text")]
        words = {row.values[name] for row in self.rows for name in texts if row.values[name]}
        known = {word.lower(): word for word in sorted(words)}
        for word in re.findall(r"'((?:[^']|'')*)'", where):
            word = word.replace("''", "'")
            if re.match(r"\d", word) or "%" in word or word.lower() in (*known, "yes", "no", ""):
                continue
            near = [known[key] for key in known if word.lower() in key][:5]
            near = near or [known[key] for key in get_close_matches(word.lower(), known, 3, 0.5)]
            hint = f"Did you mean: {', '.join(near)}?" if near else "Write days as 2026-03-14 and months as 2026-03."
            raise ValueError(f"There is no '{word}' in the table. {hint}")


def clean(text):
    """Small models write None, null or 'none' when they mean: nothing."""
    text = str(text or "").strip().rstrip(";")
    return "" if text.lower() in ("none", "null", "''", '""', "all") else text


def calculate(work, values):
    if work == "count":
        return float(len(values))
    if work == "average":
        return round(math.fsum(values) / len(values), 2)
    return round({"sum": math.fsum, "largest": max, "smallest": min}[work](values), 2)
