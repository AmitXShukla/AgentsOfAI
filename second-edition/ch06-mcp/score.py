"""How often is it right? Asks 15 questions about the sample home and compares the answers.

python score.py           the small model
python score.py --large   the larger model
"""
import argparse
import asyncio
import csv
import json
import platform
import re
import time
from datetime import date
from pathlib import Path

from agent import LARGE, SAMPLE, SAMPLE_DAY, SMALL, ask, check_model, make_model, plug_in

RIGHT = "right"
WARNED = "right, and it told you to check"
CAUGHT = "wrong, but it told you to check"
MISSED = "WRONG, AND IT DID NOT WARN YOU"


def judge(answers, expected):
    """Every word of the right answer must be there. Nothing expected means: the answer is not in the sample home."""
    parts = set(re.findall(r"\w+", re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", r"\1", in_24_hours(answers.text.lower()))))
    right = set(expected.split()) <= parts if expected else not answers.text
    if right:
        return WARNED if answers.text and answers.problems else RIGHT
    return CAUGHT if answers.problems or not answers.text else MISSED


def in_24_hours(text):
    """"3 pm" and "3:00 pm" are 15:00."""
    later = lambda found: f"{int(found[1]) % 12 + 12}:{found[2] or '00'}"
    return re.sub(r"\b(\d{1,2})(?::(\d\d))? ?p\.?m\b\.?", later, text)


async def score(model, thinker, show=print):
    with open(SAMPLE.parent / "home" / "questions.csv", encoding="utf-8-sig", newline="") as file:
        cases = list(csv.DictReader(file))
    rows, started = [], time.perf_counter()
    async with plug_in() as tools:
        for case in cases:
            answers = await ask(case["question"], tools, thinker, SAMPLE_DAY, lambda text: False, show)       # it may not write
            rows.append({"question": case["question"], "expected": case["answer"] or "no answer", "answer": answers.text or "no answer",
                         "where": case["where"], "problems": answers.problems, "result": judge(answers, case["answer"]),
                         "calls": len(answers.read), "finished": bool(answers.tries)})
            show(f"RESULT    {rows[-1]['result']}")
    seconds = time.perf_counter() - started
    count = {name: sum(row["result"] == name for row in rows) for name in (RIGHT, WARNED, CAUGHT, MISSED)}
    show("\n" + "\n".join(f"{number:>3}  {name}" for name, number in count.items()))
    return {"model": model, "day": date.today().isoformat(), "cases": len(rows), "count": count,
            "finished": sum(row["finished"] for row in rows), "seconds_per_case": round(seconds / len(rows), 1),
            "computer": f"{platform.system()} {platform.machine()}", "rows": rows}


def score_model(model, show=print):
    return asyncio.run(score(model, make_model(model), show))


def save(result, folder="results"):
    Path(folder).mkdir(exist_ok=True)
    path = Path(folder) / ("score-" + result["model"].replace(":", "-").replace("/", "-") + ".json")
    path.write_text(json.dumps(result, indent=1), encoding="utf-8")
    return path


if __name__ == "__main__":
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("--large", action="store_true")
    options.add_argument("--model")
    chosen = options.parse_args()
    model = chosen.model or (LARGE if chosen.large else SMALL)
    check_model(model)
    print(f"Model: {model}\n")
    print("\nSaved as", save(score_model(model)))
