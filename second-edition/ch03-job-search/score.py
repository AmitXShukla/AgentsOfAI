"""How often is it right? Runs the whole agent on the 12 sample openings and compares the piles.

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

from agent import open_wishes, run
from desk import Desk
from match import find_proofs
from memory import Memory
from reader import LARGE, SMALL, check_model, read_opening
from writer import write_note

RIGHT = "right"
ASKED = "it asked you to check"
SHOWN = "wrong, it showed you a job that does not fit"
HIDDEN = "WRONG, IT HID A GOOD JOB"


def judge(pile, worth_it):
    if pile == "check":
        return ASKED
    if (pile == "good") == (worth_it == "yes"):
        return RIGHT
    return SHOWN if pile == "good" else HIDDEN


def right_facts(opening, answer):
    """Remote, lowest pay and highest pay: how many of the three are right?"""
    number = lambda text: float(text) if text else None
    return ((opening.get("remote") == answer["remote"]) + (opening.get("pay_from") == number(answer["pay_from"]))
            + (opening.get("pay_to") == number(answer["pay_to"])))


def fresh_desk(folder, read, match, write, show):
    """The sample openings, with an empty memory."""
    wishes = open_wishes() | {"memory": Path(folder) / "score.db", "page": Path(folder) / "score.html"}
    return Desk(wishes, Memory(wishes["memory"]), read, match, write, show)


def score(model, thinker, read, match, write, show=print):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        desk = fresh_desk(folder, read, match, write, show)
        started = time.perf_counter()
        run(desk, thinker, show)
        seconds = time.perf_counter() - started
        items = {item["file"]: item for item in desk.memory.all()}
        finished = bool(desk.summary)
        desk.memory.db.close()

    with open(open_wishes()["openings"] / "answers.csv", encoding="utf-8-sig", newline="") as file:
        answers = list(csv.DictReader(file))
    rows, facts, notes = [], 0, [item for item in items.values() if item["note"]]
    show("")
    for answer in answers:
        item = items.get(answer["file"], {"pile": "check", "opening": {}, "reasons": ["it was not read"], "needs": []})
        facts += right_facts(item["opening"], answer)
        rows.append({"file": answer["file"], "job": f"{answer['title']}, {answer['company']}", "pile": item["pile"],
                     "result": judge(item["pile"], answer["worth_it"]), "expected": answer["why"],
                     "reasons": item["reasons"], "needs": item["needs"]})
        show(f"{answer['file']:<32}{item['pile']:<7}{rows[-1]['result']}")
    count = {name: sum(row["result"] == name for row in rows) for name in (RIGHT, ASKED, SHOWN, HIDDEN)}
    show("\n" + "\n".join(f"{number:>3}  {name}" for name, number in count.items()))
    show(f"\nPlace and pay read correctly: {facts} of {3 * len(rows)}")
    return {"model": model, "day": date.today().isoformat(), "cases": len(rows), "count": count, "facts": facts,
            "finished": finished, "notes": len(notes), "notes_to_check": sum(bool(n["note_problems"]) for n in notes),
            "note_texts": [n["note"] for n in notes], "seconds_per_case": round(seconds / len(rows), 1),
            "computer": f"{platform.system()} {platform.machine()}", "rows": rows}


def score_model(model, show=print):
    thinker = ChatOllama(model=model, temperature=0, reasoning=False, num_ctx=8192, num_predict=400)
    return score(model, thinker, partial(read_opening, model=model), partial(find_proofs, model=model),
                 partial(write_note, model=model), show)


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
