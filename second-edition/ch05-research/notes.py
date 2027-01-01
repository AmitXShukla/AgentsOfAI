"""The notebook. It is a file, so the agent can forget everything, and you can stop and go on tomorrow."""
import json
from dataclasses import dataclass
from pathlib import Path

from checks import settle


@dataclass
class Finding:
    question: str
    notes: list

    def __post_init__(self):
        self.answer, self.warnings = settle(self.notes)

    def all_text(self):
        return " ".join([self.question, *(f"{note['answer']} {note['quote']}" for note in self.notes)])

    def for_the_writer(self, number):
        if not self.notes:
            return f"{number}. {self.question} No page answers this."
        return f"{number}. {self.question} {self.answer}." + "".join(f" Warning: {warning}." for warning in self.warnings)


class Notebook:
    def __init__(self, path=None):
        self.path = Path(path) if path else None        # without a path it lives only in memory
        self.all = json.loads(self.path.read_text(encoding="utf-8")) if self.path and self.path.exists() else {}

    def open(self, question, again=False):
        if again or question not in self.all:
            self.all[question] = {"plan": [], "notes": {}, "done": []}
        self.work = self.all[question]
        return self.work

    def save(self):
        if self.path:
            self.path.write_text(json.dumps(self.all, indent=1, ensure_ascii=False), encoding="utf-8")

    def add(self, small, note):
        self.work["notes"].setdefault(small, []).append(note)
        self.save()

    def notes(self, small):
        return self.work["notes"].get(small, [])

    def findings(self):
        return [Finding(small, self.notes(small)) for small in self.work["plan"]]
