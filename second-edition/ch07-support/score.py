"""How often is it right? Works on the 20 sample messages and compares. Nobody says yes, so no money moves.

python score.py           the small model
python score.py --large   the larger model
"""
import argparse
import json
import platform
import re
import tempfile
import time
from datetime import date
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from agent import Desk, draw_path, look, open_settings, work
from checks import is_in
from guide import MEANING, Guide
from orders import open_table
from reader import LARGE, SMALL, Reader, check_model

RIGHT = "right"
YOURS = "it left the work to you"
CAUGHT = "wrong, but it asked you first"
MISSED = "WRONG, AND IT LOOKS READY"
NO = re.compile(r"\b(no|not|only|sorry|unfortunately|cannot)\b|n't\b", re.I)


def says(case, right, guide):
    """Is it the right part of the help guide, with the right words, and a no where it must be a no?"""
    draft = case.get("draft") or {}
    home = next((part for part in guide.parts if draft and is_in(draft["quote"], f"{part.title} {part.text}")), None)
    reply, choices = case.get("reply", "").lower(), right["words"].split("|")
    plain = " ".join(re.findall(r"\w+", reply))
    return (home is not None and str(home.number) == right["section"]
            and any(all(f" {word} " in f" {plain} " for word in choice.split()) for choice in choices)
            and (not right["says_no"] or bool(NO.search(reply))))


def judge(case, question, right, guide):
    kind, state = right["kind"], "waiting" if question else case.get("state", "owner")
    refused = case.get("kind") == "refund" and state == "ready"
    if kind == "refund" and question:
        return RIGHT if case["order"]["price"] == right["words"] else CAUGHT
    if kind == "owner" and state == "owner":
        return RIGHT
    if kind == "no" and state == "ready":
        return RIGHT if refused or NO.search(case["reply"]) else MISSED
    if kind == "answer" and state == "ready":
        return RIGHT if not refused and says(case, right, guide) else MISSED
    if state in ("owner", "check"):
        return YOURS
    return CAUGHT if question else MISSED


def search_score(settings, numbers):
    """Is the right part of the help guide among the first two? Only the words of the customer are used."""
    guide, messages = Guide(settings["guide"], numbers), open_table(settings["messages"])
    count = {"words": 0, "meaning": 0, "of": 0}
    for message, right in zip(messages, open_table(settings["messages"].with_name("answers.csv"))):
        if right["section"]:
            hit = lambda parts: any(str(part.number) == right["section"] for part in parts[:2])
            count["of"] += 1
            count["words"] += hit(guide.by_words(message["text"]))
            count["meaning"] += hit(guide.by_meaning(message["text"]))
    return count


def score(model, reader, guide, show=print):
    settings = open_settings()
    messages, rights = open_table(settings["messages"]), open_table(settings["messages"].with_name("answers.csv"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        settings["refunds"] = Path(folder) / "refunds.csv"
        desk, started = Desk(settings, reader, guide, show), time.perf_counter()
        path = draw_path(desk, InMemorySaver())
        work(desk, path, messages)
        seconds, paid = time.perf_counter() - started, len(open_table(settings["refunds"]))
    rows = []
    show("")
    for message, right in zip(messages, rights):
        case, question = look(path, message["number"])
        rows.append({"number": message["number"], "name": message["name"], "expected": right["kind"], "why": right["why"],
                     "result": judge(case, question, right, guide), "got": "waiting" if question else case["state"],
                     "reply": question or case.get("reply") or case.get("reason", "")})
        show(f"{message['number']:>2}. {message['name']:<16}{rows[-1]['got']:<9}{rows[-1]['result']}")
    count = {name: sum(row["result"] == name for row in rows) for name in (RIGHT, YOURS, CAUGHT, MISSED)}
    show("\n" + "\n".join(f"{number:>3}  {name}" for name, number in count.items()))
    show(f"\nRefunds without your yes: {paid}")
    return {"model": model, "day": date.today().isoformat(), "cases": len(rows), "count": count, "paid_without_yes": paid,
            "seconds_per_case": round(seconds / len(rows), 1), "computer": f"{platform.system()} {platform.machine()}", "rows": rows}


def score_model(model, show=print):
    settings = open_settings()
    guide = Guide(settings["guide"])
    return score(model, Reader(model), guide, show) | {"search": search_score(settings, guide.numbers)}


def save(result, folder="results"):
    Path(folder).mkdir(exist_ok=True)
    path = Path(folder) / ("score-" + result["model"].replace(":", "-").replace("/", "-") + ".json")
    path.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return path


if __name__ == "__main__":
    words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    words.add_argument("--large", action="store_true")
    words.add_argument("--model")
    words.add_argument("--search", action="store_true", help="only the search, by words. This needs no AI")
    chosen = words.parse_args()
    if chosen.search:
        found = search_score(open_settings(), None)
        raise SystemExit(print(f"Search by words: the right part was among the first two for {found['words']} of {found['of']} questions."))
    model = chosen.model or (LARGE if chosen.large else SMALL)
    check_model(model, MEANING)
    print(f"Model: {model}\n")
    print("\nSaved as", save(score_model(model)))
