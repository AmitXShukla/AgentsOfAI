"""Runs everything for real and saves what happened. The book reads these files.

python record.py --computer "MacBook Air M3, 16 GB"

Parts that are already recorded are skipped. Add --again to record everything once more.
"""
import argparse
from pathlib import Path

from langchain_ollama import ChatOllama

from agent import QUESTION, SAMPLE, research
from library import Library
from notes import Notebook
from reader import LARGE, SMALL, Reader, check_model
from score import save, score_model

RESULTS = Path("results")


def record_agent():
    lines = []

    def show(text):
        print(text, flush=True)
        lines.append(text)

    thinker = ChatOllama(model=SMALL, temperature=0, reasoning=False, num_ctx=8192, num_predict=300)
    research(QUESTION, Library(SAMPLE), Reader(SMALL), Notebook(), thinker, page=RESULTS / "brief.html", show=show)
    run = "\n".join(lines).strip()
    (RESULTS / "agent-run.txt").write_text(run[:run.rindex("Saved as:")].strip() + "\n", encoding="utf-8")


def record_score(model, computer):
    save(score_model(model) | {"computer": computer})


if __name__ == "__main__":
    words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    words.add_argument("--computer", required=True, help="your computer in a few words, for the caption")
    words.add_argument("--small-only", action="store_true", help="skip the larger model")
    words.add_argument("--again", action="store_true", help="record the finished parts once more")
    words.add_argument("--check", action="store_true", help="only look if the models are there")
    chosen = words.parse_args()

    models = [SMALL] if chosen.small_only else [SMALL, LARGE]
    for model in models:
        check_model(model)
    if chosen.check:
        raise SystemExit
    RESULTS.mkdir(exist_ok=True)

    parts = [("the sample question", RESULTS / "agent-run.txt", record_agent)]
    for model in models:
        file = RESULTS / f"score-{model.replace(':', '-')}.json"
        parts.append((f"the score of {model}", file, lambda model=model: record_score(model, chosen.computer)))

    failed = []
    for name, file, do in parts:
        if file.exists() and not chosen.again:
            print(f"Already recorded: {name}")
            continue
        print(f"\nRecording: {name}", flush=True)
        try:
            do()
        except Exception as error:                      # go on with the next part
            print(f"This part failed: {type(error).__name__}: {error}", flush=True)
            failed.append(name)
    if failed:
        raise SystemExit(f"\nNot recorded: {', '.join(failed)}. Run the same line again to try only these.")
    print("\nDone. Everything is in the results folder. Now build the book again.")
