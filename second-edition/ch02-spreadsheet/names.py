"""One customer, five spellings. Python finds the pairs, the model decides, and you can correct it."""
import csv
import json
import unicodedata
from collections import Counter
from difflib import SequenceMatcher

import ollama
from langchain_ollama import ChatOllama
from pydantic import BaseModel, ValidationError

SMALL = "qwen3.5:4b-q4_K_M"             # a download of about 3.3 GB
LARGE = "qwen3.5:9b-q4_K_M"             # a download of about 6.6 GB


class SameName(BaseModel):
    why: str
    same: bool


QUESTION = """In the column "{column}" of a table, people typed these two names by hand:
A: {one}
B: {other}
Are A and B the same {column}, written in two ways?
A typing mistake, or a short form such as St for Street, is the same.
Another kind of place, or another person, is not the same.
Answer only with JSON: why (a few words), and same (true or false)."""


def check_model(model):
    """Stop early, with a clear message, if the model is not there."""
    try:
        here = {found.model for found in ollama.list().models}
    except ConnectionError:
        raise SystemExit("Ollama is not running. Open the Ollama app, then try again.") from None
    if model not in here:
        raise SystemExit(f"This model is not on your computer yet. Run: ollama pull {model}")


def to_form(text, form):
    """Find the first { ... } in the answer, and check it against our form."""
    try:
        found, _ = json.JSONDecoder().raw_decode(text[text.index("{"):])
        return form.model_validate(found)
    except (ValueError, ValidationError):
        return None


def ask_same(column, one, other, model=SMALL):
    judge = ChatOllama(model=model, temperature=0, reasoning=False, num_ctx=4096, num_predict=200,
                       format=SameName.model_json_schema())
    answer = to_form(judge.invoke(QUESTION.format(column=column, one=one, other=other)).text, SameName)
    return bool(answer and answer.same)                 # no clear answer: keep them apart


def simple(name):
    """Without accents, capital letters and dots. "Café" and "CAFE" become "cafe"."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode() or name
    return " ".join(plain.lower().replace(".", " ").replace("&", " and ").split())


def alike(one, other):
    return SequenceMatcher(None, simple(one), simple(other)).ratio()


def find_names(written, column, ask, show=print):
    """Give back {what was typed: the name to use}. The most common spelling wins."""
    count, best = Counter(), {}
    for name in written:
        count[simple(name)] += 1
        best.setdefault(simple(name), Counter())[name] += 1
    means, main = {}, []
    for key, _ in count.most_common():
        name = best[key].most_common(1)[0][0]
        near = sorted((other for other in main if alike(name, other) >= 0.7), key=lambda o: -alike(name, o))
        for other in near:
            same = ask(column, name, other)
            show(f"  {column}: {name} = {other}? {'yes' if same else 'no'}")
            if same:
                name = other
                break
        else:                                           # no other name is the same
            main.append(name)
        means.update({typed: name for typed in best[key]})
    return means


def fix_names(rows, recipe, ask, show=print):
    """Give every row the clean name. Your own corrections in the names file always win."""
    file, known = recipe["names_file"], {}
    if file.exists():
        with open(file, encoding="utf-8-sig", newline="") as lines:
            known = {(line["column"], line["typed"]): line["means"] for line in csv.DictReader(lines)}
    for column in [name for name, about in recipe["columns"].items() if about["kind"] == "name"]:
        written = [row.values[column] for row in rows if row.values[column]]
        if any((column, name) not in known for name in written):
            found = find_names(written, column, ask, show)
            known = {(column, typed): name for typed, name in found.items()} | known
        for row in rows:
            if row.values[column]:
                row.values[column] = known[column, row.values[column]]
    return known


def save_names(known, file):
    with open(file, "w", encoding="utf-8-sig", newline="") as lines:
        table = csv.writer(lines)
        table.writerow(["column", "typed", "means"])
        table.writerows([column, typed, name] for (column, typed), name in sorted(known.items()))
