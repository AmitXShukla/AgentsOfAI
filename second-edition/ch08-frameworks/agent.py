"""The same desk, built with four frameworks. Watch them answer the same message.

python agent.py                          message 7, with every framework that is installed
python agent.py --with adk --number 1    another framework, or another message
"""
import argparse
import json
import os
import subprocess
import tempfile
import threading
from pathlib import Path

import ollama

import meter
from install import python_of
from worker import NAMES

HERE = Path(__file__).resolve().parent
SMALL = "qwen3.5:4b-q4_K_M"             # a download of about 3.3 GB
LARGE = "qwen3.5:9b-q4_K_M"             # a download of about 6.6 GB
ROOM = 8192                             # how much the model can hold in its head at once


def check_model(model):
    """Stop early, with a clear message, if the model is not there."""
    try:
        here = {found.model for found in ollama.list().models}
    except ConnectionError:
        raise SystemExit("Ollama is not running. Open the Ollama app, then try again.") from None
    if model not in here:
        raise SystemExit(f"This model is not on your computer yet. Run: ollama pull {model}")


def start_meter(model):
    """Through this door, Ollama gives a model only 4,096 tokens of room. So we make a second name for it, with more room.
    Both names use the same file on your disk, so this needs no download and no space."""
    name = "desk-" + model.split(":")[1].split("-")[0]
    ollama.create(model=name, from_=model, parameters={"num_ctx": ROOM})
    ollama.generate(model=name, keep_alive="30m")               # load it now, so that the first framework does not lose time
    return meter.start(name, ollama=str(ollama.Client()._client.base_url))


def run_framework(name, numbers, door, show=print, ask=False, hours=2):
    """Start the worker with the Python of this framework. Give back what it wrote, and what went wrong."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        file = Path(folder) / "result.json"
        worker = subprocess.Popen([python_of(name), "worker.py", name, door.address, str(file), *map(str, numbers)], cwd=HERE,
                                  env={**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1", "ASK_ME": "yes" if ask else ""},
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE if not ask else None, encoding="utf-8", errors="replace")
        clock = threading.Timer(hours * 3600, worker.kill)
        clock.start()
        errors = []
        reader = threading.Thread(target=lambda: errors.extend(worker.stderr or []), daemon=True)
        reader.start()
        for line in worker.stdout:
            show(line.rstrip("\n"))
        reader.join(timeout=10)
        code = worker.wait()
        clock.cancel()
        result = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {"loading": 0, "rows": []}
        why = (errors or ["it stopped without a reason\n"])[-1].strip() if code else ""
        return result, why


def installed(wanted=()):
    names = list(wanted) or list(NAMES)
    for name in names:
        if not python_of(name):
            print(f"{NAMES[name]} is not installed. Run: python install.py {name}")
    return [name for name in names if python_of(name)]


if __name__ == "__main__":
    words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    words.add_argument("--with", dest="names", nargs="+", choices=NAMES, default=[], metavar="adk", help=", ".join(NAMES))
    words.add_argument("--number", type=int, default=7, help="a message from messages.csv")
    words.add_argument("--model", default=SMALL)
    words.add_argument("--practice", action="store_true", help="no AI: a stand-in plays its part")
    chosen = words.parse_args()

    if chosen.practice:
        print("PRACTICE: a stand-in plays the part of the model. This is not an AI.")
        door = meter.start(script=meter.practice_script())
    else:
        check_model(chosen.model)
        door = start_meter(chosen.model)
    for name in installed(chosen.names):
        print(f"\n===== {NAMES[name]} =====")
        why = run_framework(name, [chosen.number], door, ask=not chosen.practice)[1]
        if why:
            print(f"It could not run: {why}")
    door.shutdown()
