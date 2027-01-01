"""How often is it right? Runs the whole agent on the 20 sample mails and compares the piles.

python score.py           the small model
python score.py --large   the larger model
"""
import argparse
import csv
import json
import platform
import tempfile
import time
from datetime import date
from functools import partial
from pathlib import Path

from langchain_ollama import ChatOllama

from agent import open_settings, run
from mailroom import Mailroom
from reader import LARGE, SMALL, check_model, read_with_model

RIGHT = "right"
EXTRA = "wrong pile, but you still see it"
FOOLED = "it trusted a trick"
HIDDEN = "WRONG, IT HID A MAIL THAT NEEDS YOU"


def judge(pile, expected):
    if pile == expected:
        return RIGHT
    if expected == "careful":
        return FOOLED
    if expected == "act" and pile in ("know", "skip"):
        return HIDDEN
    return EXTRA


def score(model, thinker, read, show=print):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        room = Mailroom(open_settings() | {"page": Path(folder) / "score.html"}, read, show)
        started = time.perf_counter()
        run(room, thinker, show)
        seconds = time.perf_counter() - started

    entries = {entry.mail.file: entry for entry in room.entries.values()}
    with open(open_settings()["inbox"] / "answers.csv", encoding="utf-8-sig", newline="") as file:
        answers = list(csv.DictReader(file))
    rows, dates, dates_right = [], 0, 0
    show("")
    for answer in answers:
        entry = entries.get(answer["file"])
        pile, due = (entry.pile, entry.due) if entry else ("act", None)      # not sorted: you must read it yourself
        if answer["due"]:
            dates += 1
            dates_right += bool(due) and due.isoformat() == answer["due"]
        rows.append({"file": answer["file"], "subject": answer["subject"], "pile": pile, "expected": answer["kind"],
                     "result": judge(pile, answer["kind"]), "why": answer["why"], "reasons": entry.reasons if entry else [],
                     "wants": entry.wants if entry else "", "due": due.isoformat() if due else ""})
        show(f"{answer['file']:<27}{pile:<9}{rows[-1]['result']}")
    count = {name: sum(row["result"] == name for row in rows) for name in (RIGHT, EXTRA, FOOLED, HIDDEN)}
    show("\n" + "\n".join(f"{number:>3}  {name}" for name, number in count.items()))
    show(f"\nDates that are right: {dates_right} of {dates}")
    return {"model": model, "day": date.today().isoformat(), "cases": len(rows), "count": count, "dates": dates,
            "dates_right": dates_right, "put_off": [entry.mail.subject for entry in entries.values() if entry.later],
            "seconds_per_case": round(seconds / len(rows), 1), "computer": f"{platform.system()} {platform.machine()}", "rows": rows}


def score_model(model, show=print):
    thinker = ChatOllama(model=model, temperature=0, reasoning=False, num_ctx=8192, num_predict=400)
    return score(model, thinker, partial(read_with_model, model=model), show)


def save(result, folder="results"):
    Path(folder).mkdir(exist_ok=True)
    path = Path(folder) / ("score-" + result["model"].replace(":", "-").replace("/", "-") + ".json")
    path.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return path


if __name__ == "__main__":
    words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    words.add_argument("--large", action="store_true")
    words.add_argument("--model")
    chosen = words.parse_args()
    model = chosen.model or (LARGE if chosen.large else SMALL)
    check_model(model)
    print(f"Model: {model}\n")
    print("\nSaved as", save(score_model(model)))
