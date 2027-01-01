"""How often is it right? Asks every question in questions.csv and compares the answer.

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

from agent import about, ask
from names import LARGE, SMALL, ask_same, check_model, fix_names
from second import second_count
from table import Table
from tidy import open_recipe, tidy

RIGHT = "right"
ASKED = "right, but it asked you to check"
CAUGHT = "wrong, and it asked you to check"
MISSED = "WRONG, AND IT DID NOT NOTICE"
NAMES = Path(__file__).parent / "names_answers.csv"


def is_right(answer, expected):
    if answer is None:
        return False
    if expected["answer"] == "can't tell":
        return bool(answer.no_answer)
    if answer.no_answer or abs(answer.results[0][1] - float(expected["number"])) > 0.01:
        return False
    if expected["answer"]:                              # "who" and "which": the first line must be right
        return answer.results[0][0].lower() == expected["answer"].lower()
    return len(answer.results) == 1


def judge(answer, check, expected):
    if is_right(answer, expected):
        return ASKED if check else RIGHT
    return CAUGHT if check else MISSED


def right_names(file=NAMES):
    with open(file, encoding="utf-8-sig", newline="") as lines:
        return {(line["column"], line["typed"]): line["means"] for line in csv.DictReader(lines)}


def score_names(ask_name, show=print):
    """Is "Caffe" the same as "Cafe"? Count the pairs that the model gets right."""
    truth, pairs = right_names(), []

    def ask_and_note(column, one, other):
        pairs.append(ask_name(column, one, other) == (truth[column, one] == truth[column, other]))
        return truth[column, one] == truth[column, other]       # go on with the right answer

    recipe = open_recipe()
    recipe["names_file"] = Path("no such file")
    fix_names(tidy(recipe)[0], recipe, ask_and_note, lambda text: None)
    show(f"Names: {sum(pairs)} of {len(pairs)} pairs are right.\n")
    return {"right": sum(pairs), "of": len(pairs)}


def sample_table():
    """The sample with the right names, as if you had read the names file and corrected it."""
    recipe = open_recipe()
    recipe["names_file"] = NAMES
    rows, _ = tidy(recipe)
    fix_names(rows, recipe, None)
    return Table(rows, recipe)


def score(model, thinker, second, ask_name, show=print):
    with open(Path(__file__).parent / "questions.csv", encoding="utf-8-sig", newline="") as file:
        questions = list(csv.DictReader(file))
    names, table, rows = score_names(ask_name, show), sample_table(), []
    for expected in questions:
        started = time.perf_counter()
        answer, check = ask(expected["question"], table, thinker, second, lambda text: None)
        seconds = round(time.perf_counter() - started, 1)
        result = judge(answer, check, expected)
        said = ("nothing" if answer is None else "can't tell" if answer.no_answer
                else " ".join(str(part) for part in answer.results[0]).strip())
        rows.append({"question": expected["question"], "result": result, "read": said, "seconds": seconds,
                     "expected": f"{expected['answer']} {expected['number']}".strip(),
                     "how": answer.how if answer else "", "check": check})
        show(f"{expected['question'][:58]:<59}{result:<34}{said}   {seconds} s")
    count = {name: sum(row["result"] == name for row in rows) for name in (RIGHT, ASKED, CAUGHT, MISSED)}
    show("\n" + "\n".join(f"{number:>3}  {name}" for name, number in count.items()))
    return {"model": model, "day": date.today().isoformat(), "cases": len(rows), "count": count, "names": names,
            "seconds_per_case": round(sum(r["seconds"] for r in rows) / max(len(rows), 1), 1),
            "computer": f"{platform.system()} {platform.machine()}", "rows": rows}


def score_model(model, show=print):
    thinker = ChatOllama(model=model, temperature=0, reasoning=False, num_ctx=8192, num_predict=600)
    return score(model, thinker, lambda question, table: second_count(question, table, about(table), model),
                 lambda column, one, other: ask_same(column, one, other, model), show)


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
