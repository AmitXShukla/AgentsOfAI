"""Runs everything for real and saves what happened. The book reads these files.

python record.py --computer "MacBook Air M3, 16 GB"

It installs the frameworks that are missing. If one of them fails, the others go on.
Parts that are already recorded are skipped. Add --again to record everything once more.
"""
import argparse
import json
from pathlib import Path

from agent import LARGE, SMALL, check_model, start_meter
from install import OTHERS, install, python_of
from score import result_file, save, score
from worker import NAMES

RESULTS = Path("results")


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

    failed, missing = [], {}
    for name in OTHERS:
        if not python_of(name) and (reason := install(name)):
            missing[name] = reason
            failed.append(f"{NAMES[name]} (not installed)")
            print(f"{NAMES[name]} could not be installed: {reason}", flush=True)
    (RESULTS / "missing.json").write_text(json.dumps(missing, indent=1), encoding="utf-8")

    for model in models:
        door = None
        for name in NAMES:
            what = f"{NAMES[name]} with {model}"
            if name in missing:
                continue
            if result_file(name, model).exists() and not chosen.again:
                print(f"Already recorded: {what}")
                continue
            print(f"\nRecording: {what}", flush=True)
            lines = []

            def show(text):
                print(text, flush=True)
                lines.append(text)

            try:
                door = door or start_meter(model)
                save(score(name, model, door, show) | {"computer": chosen.computer})
                if name == "langchain" and model == SMALL:
                    (RESULTS / "agent-run.txt").write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
            except Exception as error:                  # go on with the next framework
                print(f"This part failed: {type(error).__name__}: {error}", flush=True)
                failed.append(what)
        if door:
            door.shutdown()
    if failed:
        raise SystemExit(f"\nNot recorded: {', '.join(failed)}. Run the same line again to try only these.")
    print("\nDone. Everything is in the results folder. Now build the book again.")
