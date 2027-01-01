"""Reads one saved job posting, and turns it into a form."""
import json
import re
from pathlib import Path
from typing import Literal

import ollama
from bs4 import BeautifulSoup
from langchain_ollama import ChatOllama
from pydantic import BaseModel, ValidationError

SMALL = "qwen3.5:4b-q4_K_M"             # a download of about 3.3 GB
LARGE = "qwen3.5:9b-q4_K_M"             # a download of about 6.6 GB


class Opening(BaseModel):
    title: str
    company: str
    about: str
    place: str
    remote: Literal["yes", "no", "partly"]
    pay_from: float | None
    pay_to: float | None
    pay_per: Literal["year", "month", "hour"] | None
    must_have: list[str]
    nice_to_have: list[str]
    asks_for_money: bool


QUESTION = """Read this job posting. Answer only with JSON, with these fields:
title: the job title
company: the company that has the job
about: what the company does, and the working hours if they are unusual, in 15 words
place: the city, or "" if there is none
remote: yes, no, or partly (some days at home)
pay_from, pay_to: the pay as numbers, such as 72000, or null if it is not there
pay_per: year, month or hour, or null
must_have: what the person must have. One short line for each, in the words of the posting
nice_to_have: what is only a plus, in the same way
asks_for_money: true if the person must pay or buy something to get the job
Use only the posting. If something is not there, do not invent it.

The posting:
{text}"""


def check_model(model):
    """Stop early, with a clear message, if the model is not there."""
    try:
        here = {found.model for found in ollama.list().models}
    except ConnectionError:
        raise SystemExit("Ollama is not running. Open the Ollama app, then try again.") from None
    if model not in here:
        raise SystemExit(f"This model is not on your computer yet. Run: ollama pull {model}")


def open_posting(path):
    """Give back the text of a saved page, and its web address if we can find it."""
    raw = Path(path).read_text(encoding="utf-8", errors="replace")
    if Path(path).suffix.lower() == ".txt":
        link = re.search(r"https?://\S+", raw)
        return raw[:12000], link[0] if link else ""
    page = BeautifulSoup(raw, "html.parser")
    link = page.find("link", rel="canonical")
    for part in page(["script", "style", "nav", "aside", "footer", "form", "noscript"]):
        part.decompose()                                # menus and adverts are not the job
    title = page.title.get_text(" ", strip=True) if page.title else ""       # often the only place with the company
    main = page.find("main") or page.find("article") or page.body or page
    lines = [" ".join(line.split()) for line in f"{title}\n{main.get_text(chr(10))}".splitlines()]
    return "\n".join(line for line in lines if line)[:12000], link.get("href", "") if link else ""


def to_form(text, form):
    """Find the first { ... } in the answer, and check it against our form."""
    try:
        found, _ = json.JSONDecoder().raw_decode(text[text.index("{"):])
        return form.model_validate(found)
    except (ValueError, ValidationError):
        return None


def ask_form(question, form, model, longest):
    reader = ChatOllama(model=model, temperature=0, reasoning=False, num_ctx=8192, num_predict=longest,
                        format=form.model_json_schema())
    return to_form(reader.invoke(question).text, form)


def read_opening(text, again=False, model=SMALL):
    question = QUESTION.format(text=text)
    if again:
        question += "\n\nLook again, slowly. Copy the words and the numbers exactly."
    return ask_form(question, Opening, model, 900)
