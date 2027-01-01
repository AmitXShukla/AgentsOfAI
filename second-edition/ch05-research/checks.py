"""Plain Python that checks quotes and numbers, and compares sources. No AI in this file."""
import re

from library import words

NUMBER_WORDS = {word: str(number) for number, word in enumerate(
    "one two three four five six seven eight nine ten eleven twelve".split(), start=1)}


def numbers(text):
    """All numbers, without commas. "Two", "2" and "2.00" are the same."""
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())
    digits = {f"{float(number):.10g}" for number in re.findall(r"\d+(?:\.\d+)?", text)}
    return digits | {NUMBER_WORDS[word] for word in re.findall(r"[a-z]+", text) if word in NUMBER_WORDS}


def is_in(quote, text):
    """Is this sentence really on the page? Commas, capital letters and line breaks don't matter."""
    plain = lambda part: " " + " ".join(re.findall(r"\w+", part.lower())) + " "
    return bool(quote.strip()) and plain(quote) in plain(text)


def fact_problems(fact, page, question):
    if fact is None:
        return ["the page could not be read"]
    if not fact.found:
        return []
    found = []
    if not is_in(fact.quote, page.text):
        found.append("the quote is not on the page")
    if extra := numbers(fact.answer) - numbers(fact.quote) - numbers(question):
        found.append(f"the quote does not show {', '.join(sorted(extra))}")
    if not fact.answer.strip():
        found.append("the answer is empty")
    return found


def says_the_same(one, other):
    """Do two short answers agree? "June 30" and "June 30, 2026" do, "June 30" and "July 1" don't."""
    if numbers(one) or numbers(other):
        small, big = sorted([numbers(one), numbers(other)], key=len)
        return bool(small) and small <= big
    return len(set(words(one)) & set(words(other))) >= 0.5 * len(set(words(one)))


def settle(notes):
    """Many notes, one answer: what most websites say. If it is a tie, the newest one. And always say how sure we are."""
    if not notes:
        return "", []
    sites = lambda answer: {note["site"] for note in notes if says_the_same(answer, note["answer"])}
    best = max(notes, key=lambda note: (len(sites(note["answer"])), note["day"]))
    warnings = []
    if others := [note for note in notes if not says_the_same(best["answer"], note["answer"])]:
        warnings.append("The sources don't agree. " + "; ".join(
            f"{note['site']} ({note['day'][:4] or 'no date'}) says: {note['answer']}" for note in others))
    elif len({note["site"] for note in notes}) == 1:
        warnings.append("Only one website says this")
    return best["answer"], warnings


def sentence_problems(sentence, findings, question):
    """A sentence needs a note, and its numbers must be in this note."""
    if not sentence.notes or not all(0 < number <= len(findings) for number in sentence.notes):
        return ["it has no source"]
    known = question + " " + " ".join(findings[number - 1].all_text() for number in sentence.notes)
    if extra := numbers(sentence.text) - numbers(known):
        return [f"no note has the number {', '.join(sorted(extra))}"]
    return []
