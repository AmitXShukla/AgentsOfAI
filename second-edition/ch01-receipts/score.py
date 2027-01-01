"""How often is it right? Reads every photo and compares it with answers.csv.

python score.py                       the small model, on the 12 sample receipts
python score.py --large               the larger model
python score.py --folder my_receipts  your own photos, with your own answers.csv
"""
import argparse
import csv
import json
import platform
import time
from datetime import date
from pathlib import Path

from checks import cents, problems
from reader import LARGE, SMALL, check_model, read_receipt

RIGHT = "right"
ASKED = "right, but it asked you to check"
CAUGHT = "wrong, and it asked you to check"
MISSED = "WRONG, AND IT DID NOT NOTICE"


def is_right(receipt, answer):
    """The three things that must be right on an expense report."""
    return (receipt is not None and receipt.total is not None
            and receipt.day == date.fromisoformat(answer["date"])
            and receipt.currency == answer["currency"]
            and cents(receipt.total) == cents(float(answer["total"])))


def judge(receipt, answer):
    asked = bool(problems(receipt))
    if is_right(receipt, answer):
        return ASKED if asked else RIGHT
    return CAUGHT if asked else MISSED


def score(folder, model, read=read_receipt, show=print):
    folder, rows = Path(folder), []
    with open(folder / "answers.csv", encoding="utf-8-sig", newline="") as file:
        answers = list(csv.DictReader(file))
    for answer in answers:
        started = time.perf_counter()
        receipt = read(folder / answer["photo"], model=model)
        looks = 1
        if problems(receipt):                       # the same second look that the agent takes
            second, looks = read(folder / answer["photo"], closer=True, model=model), 2
            if not problems(second):
                receipt = second
        seconds = round(time.perf_counter() - started, 1)
        result = judge(receipt, answer)
        read_as = f"{receipt.day} {receipt.total} {receipt.currency}" if receipt else "nothing"
        rows.append({"photo": answer["photo"], "shop": answer["shop"], "result": result,
                     "expected": f"{answer['date']} {answer['total']} {answer['currency']}",
                     "read": read_as, "looks": looks, "seconds": seconds})
        show(f"{answer['photo']:<14} {result:<34} {read_as}   {seconds} s")
    count = {name: sum(row["result"] == name for row in rows) for name in (RIGHT, ASKED, CAUGHT, MISSED)}
    show("\n" + "\n".join(f"{number:>3}  {name}" for name, number in count.items()))
    return {"model": model, "day": date.today().isoformat(), "photos": len(rows), "count": count,
            "seconds_per_photo": round(sum(r["seconds"] for r in rows) / max(len(rows), 1), 1),
            "computer": f"{platform.system()} {platform.machine()}", "rows": rows}


def save(result, folder="results"):
    Path(folder).mkdir(exist_ok=True)
    path = Path(folder) / ("score-" + result["model"].replace(":", "-").replace("/", "-") + ".json")
    path.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return path


if __name__ == "__main__":
    words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    words.add_argument("--folder", default="receipts")
    words.add_argument("--large", action="store_true")
    words.add_argument("--model")
    chosen = words.parse_args()
    model = chosen.model or (LARGE if chosen.large else SMALL)
    check_model(model)
    print(f"Model: {model}\n")
    result = score(chosen.folder, model)
    if chosen.folder == "receipts":
        print("\nSaved as", save(result))
