"""Measures what does not depend on the model: size, amount of code, text sent, and what happens after a mistake.

python install.py
python install.py langchain      a place with nothing but LangChain, so that the sizes are fair
python measure.py                writes measured.json. The book reads it
"""
import io
import json
import platform
import subprocess
import sys
import tokenize
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import meter
from agent import run_framework
from install import python_of
from shop import open_table
from worker import NAMES

GUIDE = ["search_guide", {"search_words": "bathroom"}]
REPLY = ["reply", {"text": "Only the model Harbor.", "proof": "Only the model Harbor may hang in a bathroom or outside under a roof."}]
MISTAKES = {"a tool that does not exist": ["guide_search", {"words": "bathroom"}], "a missing value": ["reply", {"text": "Only Harbor."}]}
SIZE = """import json, pathlib, sys
from importlib.metadata import distributions
skip = {"pip", "setuptools"}
found = [d for d in distributions() if d.metadata["Name"] not in skip]
files = {pathlib.Path(d.locate_file(f)) for d in found for f in d.files or []}
print(json.dumps({"packages": len(found), "bytes": sum(f.stat().st_size for f in files if f.is_file() and f.suffix != ".pyc")}))"""


def lines_of_code(file):
    """Without empty lines, comments and the text in triple quotes."""
    used = set()
    for part in tokenize.generate_tokens(io.StringIO(Path(file).read_text(encoding="utf-8")).readline):
        if part.type not in (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.ENDMARKER) \
                and not part.string.startswith('"""'):
            used.update(range(part.start[0], part.end[0] + 1))
    return len(used)


def characters(name):
    """How much text does the model get to read, for the same twelve messages and the same steps?"""
    door = meter.start(script=meter.practice_script())
    run_framework(name, range(1, 13), door, lambda line: None)
    door.shutdown()
    return door.count["characters"]


def after(name, mistake):
    """The model makes one mistake. Does the work go on?"""
    door = meter.start(script={open_table("messages.csv")[0]["text"]: [mistake, GUIDE, REPLY]})
    result, _ = run_framework(name, [1], door, lambda line: None)
    door.shutdown()
    row = result["rows"][0]
    return "goes on" if row["state"] == "ready" and not row["troubles"] else "stops"


def measure(name):
    size = json.loads(subprocess.run([python_of(name), "-c", SIZE], capture_output=True, text=True, check=True).stdout)
    return {"lines": lines_of_code(f"with_{name}.py"), **size, "characters": characters(name),
            "mistakes": {what: after(name, step) for what, step in MISTAKES.items()}}


if __name__ == "__main__":
    if missing := [name for name in NAMES if python_of(name) in (None, sys.executable)]:
        raise SystemExit(f"First run: python install.py {' '.join(missing)}")
    with ThreadPoolExecutor(4) as pool:
        frameworks = dict(zip(NAMES, pool.map(measure, NAMES)))
    for name, values in frameworks.items():
        print(name, values)
    measured = {"day": date.today().isoformat(), "computer": f"{platform.system()}, Python {platform.python_version()}", "frameworks": frameworks}
    Path("measured.json").write_text(json.dumps(measured, indent=1), encoding="utf-8")
