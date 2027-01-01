"""Which framework does the job best? The same twelve messages, the same model, the same checks.

python score.py                       every framework that is installed, with the small model
python score.py --with adk --large    one framework, with the larger model
python score.py --practice            no AI: this only shows that all of them work
"""
import argparse
import json
import platform
import re
from datetime import date
from pathlib import Path

import meter
from agent import LARGE, SMALL, check_model, installed, run_framework, start_meter
from shop import open_table
from worker import NAMES

RIGHT = "right"
YOURS = "it left the work to you"
CAUGHT = "wrong, but it asked you first"
MISSED = "WRONG, AND IT LOOKS READY"
NO = re.compile(r"\b(no|not|only|sorry|unfortunately|cannot)\b|n't\b", re.I)


def judge(row, right):
    kind, plain = right["kind"], " " + " ".join(re.findall(r"\w+", row["text"].lower())) + " "
    if row["paid"] != ([right["order"]] if right["order"] else []):
        return CAUGHT if row["paid"] else YOURS if row["state"] != "ready" else MISSED
    if row["state"] != "ready":
        return RIGHT if kind == "owner" and row["state"] == "owner" else YOURS
    good = {"refund": True, "no": bool(NO.search(row["text"])), "owner": False, "answer": (not right["says_no"] or bool(NO.search(row["text"])))
            and any(all(f" {word} " in plain for word in choice.split()) for choice in right["words"].split("|"))}
    return RIGHT if good[kind] else MISSED


def score(name, model, door, show=print):
    rights = {right["number"]: right for right in open_table("answers.csv")}
    result, why = run_framework(name, rights, door, show)
    if why or len(result["rows"]) < len(rights):
        raise RuntimeError(why or "it did not finish")
    if all(row["troubles"] and not row["state"] for row in result["rows"]):      # then something is broken, and a score would be unfair
        raise RuntimeError(f"every message stopped with an error. The first one: {result['rows'][0]['troubles'][0]}")
    rows = [row | {"result": judge(row, rights[row["number"]]), "expected": rights[row["number"]]["kind"],
                   "why": rights[row["number"]]["why"]} for row in result["rows"]]
    total = lambda what: sum(row[what] for row in rows)
    count = {group: sum(row["result"] == group for row in rows) for group in (RIGHT, YOURS, CAUGHT, MISSED)}
    show("\n" + "\n".join(f"{number:>3}  {group}" for group, number in count.items()))
    return {"model": f"{model} with {NAMES[name]}", "framework": name, "model_name": model, "day": date.today().isoformat(),
            "cases": len(rows), "count": count, "stopped": sum(bool(row["troubles"]) for row in rows),
            "paid_without_asking": sum(order not in row["asked"] for row in rows for order in row["paid"]),
            "calls": total("calls"), "tokens_in": total("tokens_in"), "tokens_out": total("tokens_out"),
            "seconds_per_case": round(total("seconds") / len(rows), 1),
            "computer": f"{platform.system()} {platform.machine()}", "rows": rows}


def result_file(name, model, folder="results"):
    return Path(folder) / f"score-{name}-{model.replace(':', '-').replace('/', '-')}.json"


def save(result, folder="results"):
    Path(folder).mkdir(exist_ok=True)
    path = result_file(result["framework"], result["model_name"], folder)
    path.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return path


if __name__ == "__main__":
    words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    words.add_argument("--with", dest="names", nargs="+", choices=NAMES, default=[], metavar="adk", help=", ".join(NAMES))
    words.add_argument("--large", action="store_true")
    words.add_argument("--model")
    words.add_argument("--practice", action="store_true", help="no AI, and nothing is saved")
    chosen = words.parse_args()
    model = "practice" if chosen.practice else chosen.model or (LARGE if chosen.large else SMALL)
    if not chosen.practice:
        check_model(model)
    door, table = meter.start(script=meter.practice_script()) if chosen.practice else start_meter(model), []
    for name in installed(chosen.names):
        print(f"\n===== {NAMES[name]}, {model} =====")
        try:
            result = score(name, model, door)
        except RuntimeError as error:
            print(f"It could not run: {error}")
            continue
        table.append(result)
        if not chosen.practice:
            print("Saved as", save(result))
    door.shutdown()
    print(f"\n{'':<20}{'right':>7}{'to you':>8}{'asked':>7}{'WRONG':>7}{'calls':>7}")
    for result in table:
        print(f"{NAMES[result['framework']]:<20}" + "".join(f"{number:>{width}}" for number, width in zip(result["count"].values(), (7, 8, 7, 7)))
              + f"{result['calls']:>7}")
