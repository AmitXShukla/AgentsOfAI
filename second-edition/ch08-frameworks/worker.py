"""Runs one framework on some messages. The other programs start it with the Python of that framework.

python worker.py adk http://127.0.0.1:5000 result.json 1 2 3
"""
import importlib
import json
import logging
import os
import sys
import time
import urllib.request
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
# These frameworks look into the internet when they start. We only talk to our own computer, so we switch it off.
os.environ |= {"LITELLM_LOCAL_MODEL_COST_MAP": "True", "PYDANTIC_AI_NO_VERSION_CHECK": "1", "PYDANTIC_AI_NO_BANNER": "1"}

from shop import Shop, open_table  # noqa: E402

DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))
NAMES = {"langchain": "LangChain", "openai": "OpenAI Agents SDK", "adk": "Google ADK", "pydantic": "Pydantic AI"}


def show(text):
    print(text, flush=True)


def owner(question):
    """In the score and at night, the owner says yes to every question. The rules have already said yes too."""
    show(f"QUESTION  {question} yes")
    return True


def ask_user(question):
    show(f"QUESTION  {question} (y or n)")
    return input().strip().lower() in ("y", "yes")


def one(run, message, address, yes=owner):
    """One message. If the framework or the model stops early, we ask once more, and the same for everybody."""
    shop, troubles, started = Shop(message, yes, show), [], time.perf_counter()
    before = json.loads(DIRECT.open(address).read())
    for nudge in ("", "\n\nUse the tools. Call the next tool now."):
        try:
            run(shop, message["text"] + nudge, f"{address}/v1")
        except Exception as error:
            troubles.append(f"{type(error).__name__}: {str(error)[:200]}")
            show(f"          (it stopped: {type(error).__name__})")
        if shop.state:
            break
    after = json.loads(DIRECT.open(address).read())
    show(f"{shop.state.upper() or 'STOPPED':<10}{shop.text}")
    return {"number": message["number"], "state": shop.state, "text": shop.text, "paid": shop.paid, "asked": shop.asked,
            "problems": shop.problems, "troubles": troubles, "seconds": round(time.perf_counter() - started, 1),
            **{name: after[name] - before[name] for name in after}}


if __name__ == "__main__":
    name, address, file, *wanted = sys.argv[1:]
    logging.disable(logging.CRITICAL)
    started = time.perf_counter()
    framework = importlib.import_module(f"with_{name}")
    loading, rows = round(time.perf_counter() - started, 1), []
    say = owner
    if os.environ.get("ASK_ME"):
        say = ask_user
    for message in open_table("messages.csv"):
        if message["number"] in wanted:
            show(f"\nMESSAGE   {message['number']}. {message['name']}: {message['text']}")
            rows.append(one(framework.run, message, address, say))
            Path(file).write_text(json.dumps({"loading": loading, "rows": rows}, ensure_ascii=False), encoding="utf-8")
