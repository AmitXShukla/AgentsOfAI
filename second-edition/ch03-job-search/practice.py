"""A stand-in for the model. It is NOT an AI: it follows fixed steps and reads practice.json.

Some answers in that file are wrong on purpose, so that you can watch the checks catch them.
"""
import json
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from reader import Opening

SCRIPT = json.loads((Path(__file__).parent / "practice.json").read_text(encoding="utf-8"))


def script_for(text):
    """Every sample posting has a sentence that no other posting has."""
    return next(part for part in SCRIPT if part["find"] in text)


def practice_read(text, again=False):
    readings = script_for(text)["readings"]
    return Opening(**readings[-1 if again else 0])


def practice_match(needs, resume):
    part = next(part for part in SCRIPT if part["readings"][-1]["must_have"] == needs)
    return dict(enumerate(part["proofs"], start=1))


def practice_write(opening, needs, name, problem=""):
    notes = next(part for part in SCRIPT if part["readings"][-1]["company"] == opening.company)["notes"]
    return notes[-1 if problem else 0]


class PracticeModel(BaseChatModel):
    """Plays the part of the model, one fixed step at a time."""

    @property
    def _llm_type(self):
        return "practice"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        done = [m for m in messages if m.type == "tool"]
        lines = [x for m in done if m.name == "find_openings" for x in m.text.splitlines() if "GOOD" in x]
        unwanted = {int(x.split(".")[0]): why for x in lines
                    for word, why in (("night", "night work"), ("betting", "a betting company")) if word in x}
        finished = [m.text for m in done if m.name == "finish"]
        if not done:
            calls = [("find_openings", {})]
        elif unwanted and not any(m.name == "leave_out" for m in done):
            calls = [("leave_out", {"number": number, "reason": why}) for number, why in unwanted.items()]
        elif not finished:                              # too early, on purpose: the notes are not written yet
            calls = [("finish", {})]
        elif finished[-1].startswith("Not yet") and done[-1].name == "finish":
            numbers = json.loads(finished[-1][finished[-1].index("["):])
            calls = [("draft_note", {"number": number}) for number in numbers]
        elif done[-1].name == "draft_note":
            calls = [("finish", {})]
        else:
            calls = []
        message = AIMessage("Done." if not calls else "", tool_calls=[
            {"name": name, "args": args, "id": f"step-{len(messages)}-{i}"} for i, (name, args) in enumerate(calls)])
        return ChatResult(generations=[ChatGeneration(message=message)])
