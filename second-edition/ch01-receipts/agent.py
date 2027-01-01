"""Give it a folder of receipt photos and a request. It makes the expense report."""
import argparse
import re

import ollama
from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain_ollama import ChatOllama

from reader import SMALL, check_model, read_receipt
from shoebox import Shoebox

BROKEN = re.compile("pars|syntax|EOF|element type", re.I)            # what Ollama says about a broken tool call

RULES = """You prepare expense reports from receipt photos. Work in this order:
1. Call read_receipts.
2. For each receipt with a PROBLEM, call look_again once.
3. Call leave_out for each receipt that the user does not want in the report.
4. Call write_report with a short title and the user's dates.
Copies and receipts outside the dates are handled for you. Do not leave them out yourself."""

REQUEST = ("Make an expense report for my Chicago trip, March 9 to 12, 2026. "
           "Leave out anything personal, such as gifts.")


def build_agent(box, model):
    return create_agent(
        model,
        tools=[box.read_receipts, box.look_again, box.leave_out, box.write_report],
        system_prompt=RULES,
        middleware=[ModelCallLimitMiddleware(run_limit=25)],    # never run forever
    )


def run_once(agent, request, show):
    for step in agent.stream({"messages": [{"role": "user", "content": request}]},
                             stream_mode="updates",
                             config={"max_concurrency": 1}):        # one tool at a time, in order
        for update in step.values():
            for message in (update or {}).get("messages", []):
                for call in getattr(message, "tool_calls", []):
                    values = ", ".join(str(v) for v in call["args"].values())
                    show(f"AGENT  {call['name']}({values})")
                if message.type == "tool":
                    show("\n".join("       " + line for line in message.text.splitlines()))


def run(request, box, model, show=print):
    agent = build_agent(box, model)
    for nudge in ("", "\nThe report is not written yet. Call the next tool now."):
        try:
            run_once(agent, request + nudge, show)
        except ollama.ResponseError as error:
            if not BROKEN.search(str(error)):           # a real problem, such as too little memory
                raise
            show("       (the model wrote a broken tool call)")
        if box.summary:
            break                                       # if not, a small model forgot a step. We ask once more
    show("\n" + (box.summary or "The agent stopped before it wrote the report. Try again."))


if __name__ == "__main__":
    words = argparse.ArgumentParser(description=__doc__)
    words.add_argument("request", nargs="?", default=REQUEST)
    words.add_argument("--folder", default="receipts")
    words.add_argument("--model", default=SMALL)
    words.add_argument("--save-as", default="expense_report.xlsx")
    words.add_argument("--practice", action="store_true", help="no AI: a stand-in plays its part")
    chosen = words.parse_args()

    if chosen.practice:
        from practice import PracticeModel, practice_read
        print("PRACTICE: a stand-in plays the part of the model. This is not an AI.\n")
        run(REQUEST, Shoebox("receipts", practice_read, chosen.save_as), PracticeModel())
    else:
        check_model(chosen.model)

        def read(photo, closer=False):
            print("reading", photo.name, "again" if closer else "", flush=True)
            return read_receipt(photo, closer, chosen.model)

        thinker = ChatOllama(model=chosen.model, temperature=0, reasoning=False, num_ctx=8192, num_predict=600)
        run(chosen.request, Shoebox(chosen.folder, read, chosen.save_as), thinker)
