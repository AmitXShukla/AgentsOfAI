"""Runs everything for real and saves what happened. The book reads these files.

python record.py --computer "MacBook Air M3, 16 GB"

Parts that are already recorded are skipped. Add --again to record everything once more.
"""
import argparse
from pathlib import Path

from reader import LARGE, SMALL, check_model
from score import save, score_model

RESULTS = Path("results")


def record(model, computer):
    """One run gives both: the score, and what was on the screen."""
    lines = []

    def show(text):
        print(text, flush=True)
        lines.append(text)

    result = score_model(model, show) | {"computer": computer}
    if model == SMALL:
        run = "\n".join(lines)
        (RESULTS / "agent-run.txt").write_text(run[:run.index("Saved as:")].strip() + "\n" if "Saved as:" in run
                                               else run.strip() + "\n", encoding="utf-8")
    save(result)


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

    failed = []
    for model in models:
        if (RESULTS / f"score-{model.replace(':', '-')}.json").exists() and not chosen.again:
            print(f"Already recorded: the score of {model}")
            continue
        print(f"\nRecording: the agent and the score of {model}", flush=True)
        try:
            record(model, chosen.computer)
        except Exception as error:                      # go on with the next part
            print(f"This part failed: {type(error).__name__}: {error}", flush=True)
            failed.append(f"the score of {model}")
    if failed:
        raise SystemExit(f"\nNot recorded: {', '.join(failed)}. Run the same line again to try only these.")
    print("\nDone. Everything is in the results folder. Now build the book again.")
