"""Writes the short answer at the top of the page, and checks every sentence of it."""
from checks import sentence_problems


def write_short(question, findings, reader, show=print):
    """Give back three lists: good sentences, sentences that a person should check, and sentences that we throw out."""
    if not any(finding.notes for finding in findings):
        return [], [], []
    notes = "\n".join(finding.for_the_writer(number) for number, finding in enumerate(findings, start=1))
    sentences = reader.write(question, notes)
    problems = [f'"{sentence.text}": {problem}' for sentence in sentences for problem in sentence_problems(sentence, findings, question)]
    if problems or not sentences:
        problems = problems or ["it was empty"]
        show("\n".join(f"CHECK     {problem}" for problem in problems))
        sentences = reader.write(question, notes, "; ".join(problems))

    good, check, out = [], [], []
    for sentence in sentences:
        if problem := sentence_problems(sentence, findings, question):
            show(f"OUT       {sentence.text} ({problem[0]})")
            out.append((sentence, problem[0]))
            continue
        used = "\n".join(findings[number - 1].for_the_writer(number) for number in sentence.notes)
        (good if reader.supports(used, sentence.text) else check).append(sentence)
    return good, check, out
