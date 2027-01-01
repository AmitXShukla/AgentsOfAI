"""What Python can check without AI."""
import re

DANGER = re.compile(r"\b(shock|burn(ed|t)|fire|smoke|hurt|injur\w+|bleed\w*|doctor|hospital|lawyer|court|police)\b", re.I)
PROMISE = re.compile(r"\b(we|i)\b[^.!?]{0,30}\b(refund(ed)?|pay|paid|money)\b", re.I)


def numbers(text):
    """All numbers. 118 and 118.00 are the same."""
    return {f"{float(number):.10g}" for number in re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d{3})", "", text))}


def is_in(line, text):
    """Commas, capital letters and line breaks don't matter."""
    plain = lambda part: " " + " ".join(re.findall(r"\w+", part.lower())) + " "
    return bool(line.strip()) and plain(line) in plain(text)


def problems(answer, parts, message):
    """What is wrong with this answer from the help guide?"""
    if answer is None:
        return ["the model did not fill in the form"]
    home = next((part for part in parts if is_in(answer.quote, f"{part.title} {part.text}")), None)
    if not home:
        return ["the quote is not in the help guide"]
    found = []
    if extra := numbers(answer.reply) - numbers(home.text) - numbers(message["text"]):
        found.append(f"the help guide does not say {', '.join(sorted(extra))}")
    if PROMISE.search(answer.reply) and not PROMISE.search(home.text):
        found.append("it promises money, and only you can do that")
    if not answer.reply.strip():
        found.append("there is no reply")
    return found
