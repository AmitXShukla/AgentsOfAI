"""Compares what a job needs with your resume, line by line."""
from pathlib import Path

from pydantic import BaseModel

from checks import too_many_years, words
from reader import SMALL, ask_form


class Proof(BaseModel):
    need: int
    line: int


class Proofs(BaseModel):
    proofs: list[Proof]


QUESTION = """This is a resume. Every line has a number:
{resume}

This is what a job needs:
{needs}

For each need, find the one line of the resume that proves it. If no line proves it, write 0.
Be strict. A line about something else is not a proof.
Answer only with JSON, such as {{"proofs": [{{"need": 1, "line": 4}}, {{"need": 2, "line": 0}}]}}"""


def open_resume(path):
    """The lines of the resume. Headings and empty lines are left out."""
    lines = [line.strip().lstrip("-*• ") for line in Path(path).read_text(encoding="utf-8").splitlines()]
    return [line for line in lines if line and not line.startswith("#")]


def numbered(lines):
    return "\n".join(f"{number}. {line}" for number, line in enumerate(lines, start=1))


def find_proofs(needs, resume, model=SMALL):
    """Ask the model for {need number: line number}."""
    answer = ask_form(QUESTION.format(resume=numbered(resume), needs=numbered(needs)), Proofs, model, 600)
    return {proof.need: proof.line for proof in answer.proofs} if answer else None


def judge_needs(needs, found, resume, years):
    """Python has the last word: proven, check or missing. And it keeps the line that proves it."""
    results = []
    for number, need in enumerate(needs, start=1):
        line = (found or {}).get(number, 0)
        proof = resume[line - 1] if 0 < line <= len(resume) else ""
        if not proof or too_many_years(need, years):
            state, proof = "missing", ""
        elif words(need) & words(proof):
            state = "proven"
        else:
            state = "check"                             # not one word in common. Maybe it is fine, maybe not
        results.append({"need": need, "state": state, "proof": proof})
    return results
