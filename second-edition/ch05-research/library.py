"""A folder with saved web pages, and a small search engine for it. No internet, and no AI."""
import math
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

SMALL_WORDS = set("""a an and are as at be by can do does for from has have how i in is it its long many much not of on one or our
should that the this to up was what when which who will with you your""".split())


@dataclass
class Page:
    title: str
    address: str
    day: str = ""                   # 2026-01-15, or empty if the page doesn't say it
    text: str = ""

    @property
    def site(self):
        return (urlsplit(self.address).hostname or self.address).removeprefix("www.")


def words(text):
    """The words that matter, without a plural s. "Bikes" and "bike" are the same."""
    found = re.findall(r"\w+", re.sub(r"(?<=\d),(?=\d{3})", "", text.lower()))
    return [word.rstrip("s") if len(word) > 3 else word for word in found if word not in SMALL_WORDS]


class Library:
    def __init__(self, folder):
        self.pages = [open_page(path) for path in sorted(Path(folder).iterdir())
                      if path.suffix.lower() in (".html", ".htm", ".txt")]
        self.found_in = {}                              # in how many pages is this word?
        for page in self.pages:
            for word in set(words(f"{page.title} {page.text}")):
                self.found_in[word] = self.found_in.get(word, 0) + 1

    def search(self, text, count=4):
        """The best pages for these words. A rare word counts more than a common one."""
        scores = []
        for number, page in enumerate(self.pages):
            title, body = set(words(page.title)), set(words(page.text))
            points = sum(math.log(1 + len(self.pages) / self.found_in[word]) * (2 if word in title else 1)
                         for word in set(words(text)) if word in title | body)
            scores.append((-points, number, page))
        return [page for points, _, page in sorted(scores, key=lambda item: item[:2])[:count] if points]


def open_page(path):
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix.lower() == ".txt":
        return Page(path.stem, path.name, "", raw)
    page = BeautifulSoup(raw, "html.parser")
    title = page.title.get_text(" ", strip=True) if page.title else path.stem
    link = page.find("link", rel="canonical")
    day = page.find("meta", property=re.compile("(modified|published)_time"))
    for part in page(["script", "style", "nav", "aside", "footer", "form", "noscript"]):
        part.decompose()                                # menus and adverts are not the text
    main = page.find("main") or page.find("article") or page.body or page
    lines = [" ".join(line.split()) for line in main.get_text("\n").splitlines()]
    return Page(title, link.get("href", path.name) if link else path.name,
                day.get("content", "")[:10] if day else "", "\n".join(line for line in lines if line))


def best_parts(text, question, size=7000):
    """A long page doesn't fit into a small model. Keep the paragraphs that talk about the question."""
    if len(text) <= size:
        return text
    parts, wanted = [part[:size] for part in text.split("\n") if part.strip()], set(words(question))
    order = sorted(range(len(parts)), key=lambda number: -len(wanted & set(words(parts[number]))))
    chosen, length = [], 0
    for number in order:
        if length + len(parts[number]) > size:
            break
        chosen.append(number)
        length += len(parts[number]) + 1
    return "\n".join(parts[number] for number in sorted(chosen))
