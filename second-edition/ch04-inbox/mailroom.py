"""The room where the mails are sorted. Its three methods are the agent's tools."""
from dataclasses import dataclass, field
from datetime import date

from checks import day_text, decide, problems, to_day, warnings
from mails import open_inbox
from page import write_page
from reader import read_with_model


@dataclass
class Entry:
    mail: object
    pile: str
    reasons: list
    wants: str = ""
    proof: str = ""
    until: str = ""                 # the words of the mail
    due: date | None = None         # the day that Python made from them
    later: str = ""


@dataclass
class Mailroom:
    settings: dict
    read: object = read_with_model
    show: object = print
    entries: dict = field(default_factory=dict)
    summary: str = ""

    # ---- the three tools ----

    def sort_mails(self) -> str:
        """Read and sort all mails. Call this first, and only once."""
        if not self.entries:
            for number, mail in enumerate(open_inbox(self.settings["inbox"], self.settings.get("address", "")), start=1):
                self.entries[number] = self.sort(mail)
        lines = [self.line(number) for number, entry in self.entries.items() if entry.pile == "act" and not entry.later]
        others = len(self.entries) - len(lines)
        return "\n".join(lines or ["Nothing needs the user."]) + f"\n({others} other mails are sorted. Do nothing with them.)"

    def later(self, number: int, reason: str) -> str:
        """Put off one mail that the user does not want to see now. Give a short reason. The mail stays on the page."""
        entry = self.entries.get(number)
        if not entry or entry.pile != "act":
            return f"Not possible. There is no mail {number} in the list."
        if entry.due and (entry.due - self.settings["today"]).days <= self.settings["soon"]:
            return f"Not possible. Mail {number} has a date very soon: {day_text(entry.due)}. The user must see it."
        entry.later = reason or "you asked for it"
        return f"Mail {number} can wait: {reason}"

    def finish(self) -> str:
        """Write the page for the user. Call this last."""
        if not self.entries:
            return "Not yet. First call sort_mails."
        self.summary = write_page(self.settings, self.entries)
        return "The page is written. You are done."

    # ---- helpers, not tools ----

    def sort(self, mail):
        reading = self.read(mail, self.settings["owner"])
        troubles = problems(reading, mail)
        if troubles:                                # a second look, as in the other chapters
            self.show(f"CHECK     {mail.file}: {'; '.join(troubles)}. Look again")
            second = self.read(mail, self.settings["owner"], again=True)
            if len(problems(second, mail)) < len(troubles):
                reading, troubles = second, problems(second, mail)
        pile, reasons = decide(mail, reading, troubles, warnings(mail, self.settings["known"]), self.settings["known"])
        self.show(f"READ      {mail.file}: {pile.upper()} {'(' + '; '.join(reasons) + ')' if reasons else ''}".rstrip())
        entry = Entry(mail, pile, reasons)
        if reading:
            entry.wants, entry.proof, entry.until = reading.wants, reading.proof, reading.until
            entry.due = to_day(reading.until, mail.sent) if not troubles else None
        return entry

    def line(self, number):
        """What the agent sees of a mail. It never sees the mail itself."""
        entry = self.entries[number]
        due = day_text(entry.due) if entry.due else entry.until or "no date"
        return f"{number}. {entry.mail.name} | {entry.wants[:120]} | {due}"
