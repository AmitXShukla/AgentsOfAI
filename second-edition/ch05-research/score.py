"""How often is it right? Asks 12 small questions about the sample pages and compares the answers.

python score.py           the small model
python score.py --large   the larger model
"""
import argparse
import csv
import json
import platform
import time
from datetime import date
from pathlib import Path

from langchain_ollama import ChatOllama

from agent import SAMPLE, find_out
from checks import settle
from library import Library, words
from notes import Notebook
from reader import LARGE, SMALL, Reader, check_model

RIGHT = "right"
WARNED = "right, and it told you to check"
CAUGHT = "wrong, but it told you to check"
MISSED = "WRONG, AND IT DID NOT WARN YOU"


def judge(answer, warnings, expected):
    """Every word of the right answer must be there. Nothing expected means: no page has the answer."""
    right = set(words(expected)) <= set(words(answer)) if expected else not answer
    loud = bool(warnings) or not answer             # "I could not find it" is loud too
    return (WARNED if warnings else RIGHT) if right else (CAUGHT if loud else MISSED)


def score(model, reader, thinker, show=print):
    source, notebook, rows = Library(SAMPLE), Notebook(), []
    notebook.open("score")
    with open(SAMPLE / "answers.csv", encoding="utf-8-sig", newline="") as file:
        cases = list(csv.DictReader(file))
    started = time.perf_counter()
    for case in cases:
        task = find_out(case["question"], source, reader, notebook, thinker, show)
        answer, warnings = settle(notebook.notes(case["question"]))
        result = judge(answer, warnings, case["answer"])
        rows.append({"question": case["question"], "expected": case["answer"] or "no answer", "answer": answer or "no answer",
                     "warnings": warnings, "result": result, "why": case["why"], "searches": task.searches,
                     "read": len(task.already_read), "finished": task.finished})
        show(f"ANSWER    {answer or 'not found'}  ->  {result}")
    seconds = time.perf_counter() - started
    count = {name: sum(row["result"] == name for row in rows) for name in (RIGHT, WARNED, CAUGHT, MISSED)}
    show("\n" + "\n".join(f"{number:>3}  {name}" for name, number in count.items()))
    return {"model": model, "day": date.today().isoformat(), "cases": len(rows), "count": count,
            "finished": sum(row["finished"] for row in rows), "pages_read": sum(row["read"] for row in rows),
            "seconds_per_case": round(seconds / len(rows), 1), "computer": f"{platform.system()} {platform.machine()}", "rows": rows}


def score_model(model, show=print):
    return score(model, Reader(model), ChatOllama(model=model, temperature=0, reasoning=False, num_ctx=8192, num_predict=300), show)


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
