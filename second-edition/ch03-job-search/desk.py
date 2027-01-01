"""The desk where the openings lie. Its four methods are the agent's tools."""
from pathlib import Path

from checks import decide, problems, words
from match import find_proofs, judge_needs, open_resume
from page import write_page
from reader import Opening, open_posting, read_opening
from writer import careful_note, write_note


class Desk:
    def __init__(self, wishes, memory, read=read_opening, match=find_proofs, write=write_note, show=print):
        self.wishes, self.memory, self.show = wishes, memory, show
        self.read, self.match, self.write = read, match, write
        self.resume = open_resume(wishes["resume"])
        self.summary = ""

    # ---- the four tools ----

    def find_openings(self) -> str:
        """Read all new job openings and compare them with the resume. Call this first, and only once."""
        for path in sorted(Path(self.wishes["openings"]).iterdir()):
            if path.suffix.lower() in (".html", ".htm", ".txt"):
                text, link = open_posting(path)
                if not self.memory.knows(text):
                    self.study(path, text, link)
        others = len(self.memory.all("new")) - len(self.good())
        good = "\n".join(self.line(item) for item in self.good()) or "Nothing new is good today."
        return f"{good}\n({others} others are handled. Do nothing with them.)"

    def leave_out(self, number: int, reason: str) -> str:
        """Leave out one opening that the user does not want. Give a short reason."""
        if not (item := self.find(number)):
            return f"There is no new opening {number}."
        self.memory.change(number, pile="no", reasons=[f"you don't want it: {reason}"])
        return f"{number} is left out: {reason}"

    def draft_note(self, number: int) -> str:
        """Write a first note for one GOOD opening. The note is saved for the user. It is never sent."""
        item = self.find(number)
        if not item or item["pile"] != "good":
            return f"Not possible. Only these openings are GOOD: {[i['number'] for i in self.good()]}"
        opening = Opening(**item["opening"])
        note, found = careful_note(opening, item["needs"], self.resume, self.wishes["name"], self.write, self.show)
        self.memory.change(number, note=note, note_problems=found)
        return f"The note for {number} is saved." + (f" The user must check it: {'; '.join(found)}" if found else "")

    def finish(self) -> str:
        """Write the page for the user. Call this last."""
        waiting = [item["number"] for item in self.good() if not item["note"]]
        if waiting:
            return f"Not yet. First call draft_note, or leave_out, for these openings: {waiting}"
        self.summary = write_page(self.wishes["page"], self.memory, self.wishes)
        for item in self.memory.all("new"):
            self.memory.change(item["number"], status="shown")
        return "The page is written. You are done."

    # ---- helpers, not tools ----

    def study(self, path, text, link):
        """Read, check, compare, decide. Then remember it at once."""
        opening = self.read(text)
        troubles = problems(opening, text)
        if troubles:                                    # a second look, as with the receipts in chapter 1
            self.show(f"CHECK     {path.name}: {'; '.join(troubles)}. Look again")
            second = self.read(text, again=True)
            if len(problems(second, text)) < len(troubles):
                opening, troubles = second, problems(second, text)
        needs = []
        if opening and opening.must_have:
            found = self.match(opening.must_have, self.resume)
            needs = judge_needs(opening.must_have, found, self.resume, self.wishes["years"])
            if found is None:
                troubles = [*troubles, "the resume could not be compared"]
        pile, reasons = decide(opening, needs, troubles, text, self.wishes)
        if opening and (twin := self.twin(opening)):
            pile, reasons = "no", [f"it is the same job as number {twin}"]
        self.memory.add(text, file=path.name, link=link, pile=pile, reasons=reasons, needs=needs,
                        opening=opening.model_dump() if opening else {"title": path.name, "company": ""})
        self.show(f"READ      {path.name}: {pile.upper()} {'(' + '; '.join(reasons) + ')' if reasons else ''}".rstrip())

    def twin(self, opening):
        """The same title at the same company, from another website."""
        for item in self.memory.all():
            if all(words(item["opening"][name]) == words(getattr(opening, name)) for name in ("title", "company")):
                return item["number"]
        return None

    def find(self, number):
        return next((item for item in self.memory.all("new") if item["number"] == number), None)

    def good(self):
        return [item for item in self.memory.all("new") if item["pile"] == "good"]

    def line(self, item):
        opening = item["opening"]
        proven = sum(need["state"] == "proven" for need in item["needs"])
        return (f"{item['number']}. GOOD | {opening['title']} | {opening['company']} | {opening['about']} | "
                f"{proven} of {len(item['needs'])} must-haves")
