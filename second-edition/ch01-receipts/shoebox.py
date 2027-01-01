"""The shoebox holds the receipts. Its four methods are the agent's tools."""
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from checks import problems, same_purchase
from reader import Receipt, read_receipt
from report import write_excel

PHOTOS = {".jpg", ".jpeg", ".png", ".heic", ".webp"}


@dataclass
class Entry:
    photo: Path
    receipt: Receipt | None
    problems: list = field(default_factory=list)
    looks: int = 1
    copy_of: int | None = None
    left_out: str = ""


class Shoebox:
    def __init__(self, folder, read=read_receipt, save_as="expense_report.xlsx"):
        self.folder, self.read, self.save_as = Path(folder), read, Path(save_as)
        self.entries = {}               # number -> Entry
        self.summary = ""

    # ---- the four tools ----

    def read_receipts(self) -> str:
        """Read every receipt photo in the folder. Call this first, and only once."""
        if not self.entries:
            photos = sorted(p for p in self.folder.iterdir() if p.suffix.lower() in PHOTOS)
            for number, photo in enumerate(photos, start=1):
                receipt = self.read(photo)
                self.entries[number] = Entry(photo, receipt, problems(receipt))
            self.find_copies()
        return "\n".join(self.line(number) for number in self.entries) or "The folder is empty."

    def look_again(self, number: int) -> str:
        """Read one receipt again, with a clearer picture. Use it for a receipt with a PROBLEM."""
        if number not in self.entries:
            return f"There is no receipt {number}."
        entry = self.entries[number]
        entry.looks += 1
        second = self.read(entry.photo, closer=True)
        if not problems(second):        # keep the second reading only if it passes the checks
            entry.receipt, entry.problems = second, []
            self.find_copies()
        return self.line(number)

    def leave_out(self, number: int, reason: str) -> str:
        """Leave out a receipt that the user does not want in the report. Give a short reason."""
        if number not in self.entries:
            return f"There is no receipt {number}."
        self.entries[number].left_out = reason
        return f"Receipt {number} is left out: {reason}"

    def write_report(self, title: str, first_day: date, last_day: date) -> str:
        """Write the expense report for these days. Dates are YYYY-MM-DD. Call this last."""
        if not self.entries:
            return "Not yet. Call read_receipts first."
        waiting = [n for n, e in self.entries.items() if e.problems and e.looks < 2 and not e.left_out]
        if waiting:
            return f"Not yet. First call look_again for these receipts: {waiting}"
        ready, check, left_out = [], [], []
        for number, entry in self.entries.items():
            day = entry.receipt.day if entry.receipt else None
            if entry.left_out:
                left_out.append((number, entry, entry.left_out))
            elif day and not first_day <= day <= last_day:
                left_out.append((number, entry, "outside the dates"))
            elif entry.problems:
                check.append((number, entry, "; ".join(entry.problems)))
            elif entry.copy_of:
                check.append((number, entry, f"looks like a copy of receipt {entry.copy_of}"))
            else:
                ready.append((number, entry, ""))
        self.summary = write_excel(self.save_as, title, first_day, last_day, ready, check, left_out)
        return "The report is written. You are done."

    # ---- helpers, not tools ----

    def find_copies(self):
        seen = []
        for number, entry in self.entries.items():
            entry.copy_of = None
            if entry.receipt is None:
                continue
            for earlier in seen:
                if same_purchase(self.entries[earlier].receipt, entry.receipt):
                    entry.copy_of = earlier
                    break
            else:
                seen.append(number)

    def line(self, number):
        entry, r = self.entries[number], self.entries[number].receipt
        text = f"{number}. "
        if r:
            text += f"{r.day} | {r.shop} | {r.total or 0:.2f} {r.currency} | {r.category} | {r.bought}"
        if entry.problems:
            text += f" | PROBLEM: {'; '.join(entry.problems)}"
        if entry.copy_of:
            text += f" | looks like a copy of {entry.copy_of}"
        return text
