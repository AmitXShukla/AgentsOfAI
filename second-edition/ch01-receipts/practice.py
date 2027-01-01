"""A stand-in for the model. It is NOT an AI: it follows fixed steps.

Use it to see the whole program work before you download a model, and to test the
code. It reads its answers from practice_readings.json. Some first answers in that
file are wrong on purpose, so that you can watch the checks catch them.
"""
import json
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from reader import Receipt

READINGS = json.loads((Path(__file__).parent / "practice_readings.json").read_text(encoding="utf-8"))


def practice_read(photo, closer=False):
    looks = READINGS[photo.name]
    return Receipt.model_validate(looks[-1] if closer else looks[0])


class PracticeModel(BaseChatModel):
    """Plays the part of the model, one fixed step at a time."""

    @property
    def _llm_type(self):
        return "practice"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        done = [m.name for m in messages if m.type == "tool"]
        lines = next((m.text.splitlines() for m in messages if m.name == "read_receipts"), [])
        number = lambda line: int(line.split(".")[0])
        if not done:
            calls = [("read_receipts", {})]
        elif "look_again" not in done:
            calls = [("look_again", {"number": number(x)}) for x in lines if "PROBLEM" in x]
        elif "leave_out" not in done:
            calls = [("leave_out", {"number": number(x), "reason": "a personal gift"})
                     for x in lines if "puzzle" in x]
        elif "write_report" not in done:
            calls = [("write_report", {"title": "Chicago trip", "first_day": "2026-03-09",
                                       "last_day": "2026-03-12"})]
        else:
            calls = []
        message = AIMessage("Done." if not calls else "", tool_calls=[
            {"name": name, "args": args, "id": f"step-{len(messages)}-{i}"}
            for i, (name, args) in enumerate(calls)])
        return ChatResult(generations=[ChatGeneration(message=message)])
