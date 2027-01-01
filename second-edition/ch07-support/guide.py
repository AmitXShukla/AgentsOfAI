"""The help guide: open it, cut it into parts, and find the parts that belong to a question."""
import math
import re
from dataclasses import dataclass
from pathlib import Path

import ollama
from pypdf import PdfReader

MEANING = "qwen3-embedding:0.6b-q8_0"       # a download of about 640 MB. It turns a text into numbers
TASK = "Instruct: Find the part of the help guide that answers this customer\nQuery: "
HEADING = re.compile(r"^(?:#+ *)?(\d+)\. +(\S.{1,60})$|^#+ +(\S.{1,60})$")
COMMON = set("a about am an and any are at be can do does for from have how i if in is it me my not of on or our please so "
             "that the there this to was we what when which will with you your".split())


@dataclass
class Part:
    number: int
    title: str
    text: str
    page: int = 1


def words(text):
    """The words that say something. Lamp and lamps are the same."""
    return [re.sub(r"s$", "", word) for word in re.findall(r"\w+", text.lower()) if word not in COMMON]


def open_pages(path):
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        return [page.extract_text() for page in PdfReader(path).pages]
    return [path.read_text(encoding="utf-8")]


def cut(pages, longest=120):
    """One part for each heading, such as "4. Returns". Without headings: pieces of about 120 words."""
    parts = []
    for page, text in enumerate(pages, start=1):
        for line in text.splitlines():
            if found := HEADING.match(line.strip()):
                parts.append(Part(len(parts) + 1, found[2] or found[3], "", page))
            elif parts:
                parts[-1].text = f"{parts[-1].text} {line.strip()}".strip()
    if parts:
        return [part for part in parts if part.text]
    for page, text in enumerate(pages, start=1):
        every = text.split()
        for start in range(0, len(every), longest):
            parts.append(Part(len(parts) + 1, f"Page {page}", " ".join(every[start:start + longest]), page))
    return parts


def turn_into_numbers(texts):
    return ollama.embed(model=MEANING, input=texts).embeddings


def close(one, other):
    """How near are two texts? 1 means: the same direction."""
    size = math.sqrt(sum(a * a for a in one) * sum(b * b for b in other))
    return sum(a * b for a, b in zip(one, other)) / size if size else 0


class Guide:
    def __init__(self, path, numbers=turn_into_numbers):
        self.parts = cut(open_pages(path))
        self.numbers = numbers                  # None means: search only by words
        self.places = numbers([f"{part.title}. {part.text}" for part in self.parts]) if numbers else []

    def by_words(self, text):
        """A part gets points for each word of the question. A rare word counts more."""
        asked, scores = set(words(text)), []
        bags = [set(words(f"{part.title} {part.text}")) for part in self.parts]
        for part, bag in zip(self.parts, bags):
            points = sum(math.log(1 + len(bags) / sum(word in other for other in bags)) for word in asked & bag)
            scores.append((points, part))
        return [part for points, part in sorted(scores, key=lambda item: -item[0]) if points]

    def by_meaning(self, text):
        if not self.numbers:
            return []
        question = self.numbers([TASK + text])[0]
        return sorted(self.parts, key=lambda part: -close(question, self.places[part.number - 1]))

    def search(self, text):
        """The best two by meaning and the best two by words. One part can be in both lists."""
        found = self.by_meaning(text)[:2] + self.by_words(text)[:2]
        return list({part.number: part for part in found}.values())
