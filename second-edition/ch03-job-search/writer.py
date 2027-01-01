"""Writes a first note. The writer sees only what your resume proves."""
from langchain_ollama import ChatOllama

from checks import note_problems
from reader import SMALL

QUESTION = """Write a short first note to a company, from {name}.
The job: {title} at {company}

These are the only facts that you know about {name}:
{facts}

Rules:
- Begin with "Hello {company} team,". End with the name {name}.
- 50 to 110 words, simple and friendly, in the first person.
- Use two or three of the facts that fit the job best. Keep every number as it is.
- Do not add any other fact, skill or number. Do not leave anything to fill in.
Write only the note."""


def write_note(opening, needs, name, model=SMALL, problem=""):
    facts = dict.fromkeys(need["proof"] for need in needs if need["state"] == "proven")
    question = QUESTION.format(name=name, title=opening.title, company=opening.company,
                               facts="\n".join(f"- {fact}" for fact in facts))
    if problem:
        question += f"\n\nYour last note had a mistake: {problem}. Write a new one without it."
    writer = ChatOllama(model=model, temperature=0, reasoning=False, num_ctx=4096, num_predict=400)
    return writer.invoke(question).text.strip()


def careful_note(opening, needs, resume, name, write=write_note, show=print):
    """Two tries. If the second note still has a problem, you will see it next to the note."""
    note = write(opening, needs, name)
    found = note_problems(note, opening, needs, resume, name)
    if found:
        show(f"CHECK     the note to {opening.company}: {'; '.join(found)}. Once more")
        note = write(opening, needs, name, problem="; ".join(found))
        found = note_problems(note, opening, needs, resume, name)
    return note, found
