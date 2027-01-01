"""Remembers every opening in a small database, so that nobody reads the same job twice."""
import hashlib
import json
import sqlite3
from datetime import date

TABLE = """CREATE TABLE IF NOT EXISTS openings (
    number INTEGER PRIMARY KEY, mark TEXT UNIQUE, file TEXT, link TEXT, first_day TEXT,
    pile TEXT, reasons TEXT, opening TEXT, needs TEXT, note TEXT DEFAULT '', note_problems TEXT DEFAULT '[]',
    status TEXT DEFAULT 'new', status_day TEXT)"""
LISTS = ("reasons", "opening", "needs", "note_problems")        # kept as JSON text


def mark_of(text):
    """A short mark that is always the same for the same text."""
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class Memory:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute(TABLE)

    def knows(self, text):
        return self.db.execute("SELECT 1 FROM openings WHERE mark = ?", [mark_of(text)]).fetchone() is not None

    def add(self, text, **values):
        values = {name: json.dumps(value) if name in LISTS else value for name, value in values.items()}
        values |= {"mark": mark_of(text), "first_day": date.today().isoformat()}
        with self.db:
            self.db.execute(f"INSERT INTO openings ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})",
                            list(values.values()))

    def change(self, number, **values):
        values = {name: json.dumps(value) if name in LISTS else value for name, value in values.items()}
        with self.db:
            changed = self.db.execute(f"UPDATE openings SET {', '.join(f'{name} = ?' for name in values)} WHERE number = ?",
                                      [*values.values(), number])
        return changed.rowcount == 1

    def all(self, status=None):
        rows = self.db.execute("SELECT * FROM openings ORDER BY number").fetchall()
        return [{**row, **{name: json.loads(row[name]) for name in LISTS}} for row in map(dict, rows)
                if status is None or row["status"] == status]

    def forget(self):
        """Read everything again, for example after you change your resume. Sent notes are kept."""
        with self.db:
            self.db.execute("DELETE FROM openings WHERE status IN ('new', 'shown')")
