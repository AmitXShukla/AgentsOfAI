"""The agent's last step: an answer with proof. Python looks if the proof was really read."""
import re


def numbers(text):
    """All numbers. 1,150 and 1150 are the same, and so are 689 and 689.00."""
    return {f"{float(number):.10g}" for number in re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d{3})", "", text))}


def is_in(line, text):
    """Commas, capital letters and line breaks don't matter."""
    plain = lambda part: " " + " ".join(re.findall(r"\w+", part.lower())) + " "
    return bool(line.strip()) and plain(line) in plain(text)


class Answers:
    def __init__(self, question, today):
        self.known = f"{question}\n{today}"             # numbers that the agent may use without a proof
        self.read = []                                  # [(tool, text)], everything that the tools gave back
        self.text, self.proofs, self.problems, self.tries = "", [], [], 0

    # ---- two tools ----

    def answer(self, text: str, proofs: list[str]) -> str:
        """Give the answer to the user. text: one or two sentences.
        proofs: the lines that show it, copied word for word from what the tools gave back."""
        self.tries += 1
        self.text, self.proofs = text.strip(), [self.find(line) for line in proofs if line.strip()]
        self.problems = self.check(text, proofs)
        if self.problems and self.tries < 3:
            return f"Not yet. {'; '.join(self.problems)}. Correct it, and call answer again."
        return "The answer is saved. If the user asked for a note, add it now. Then stop."

    def not_found(self, reason: str) -> str:
        """Use this when the files, the notes and the calendar don't have the answer."""
        if not self.read:
            return "Not yet. Look with the other tools first."
        self.text, self.proofs, self.problems = "", [], [reason or "nothing found"]
        self.tries += 1
        return "Thank you. You are done."

    # ---- helpers, not tools ----

    def check(self, text, proofs):
        found, everything = [], "\n".join(text for _, text in self.read)
        if not any(line.strip() for line in proofs):
            found.append("There is no proof")
        for line in proofs:
            if line.strip() and not is_in(line, everything):
                found.append(f'No tool gave you the line "{line}"')
        if extra := numbers(text) - numbers(f"{everything}\n{self.known}"):
            found.append(f"You have not read the number {', '.join(sorted(extra))} anywhere")
        return found

    def find(self, line):
        """Which tool gave us this line?"""
        return next((tool for tool, text in self.read if is_in(line, text)), "nowhere"), line
