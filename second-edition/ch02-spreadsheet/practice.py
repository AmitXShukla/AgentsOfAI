"""A stand-in for the model. It is NOT an AI: it follows fixed steps from practice.json.

Some steps in that file are wrong on purpose, so that you can watch the checks catch them.
"""
import json
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from second import Plan, follow

SCRIPT = json.loads((Path(__file__).parent / "practice.json").read_text(encoding="utf-8"))


def practice_same(column, one, other):
    return [one, other] not in SCRIPT["different"] and [other, one] not in SCRIPT["different"]


def practice_second(question, table):
    empty = {"needs": "", "possible": True, "column": "", "where": "", "per": ""}
    return follow(Plan(**{**empty, **SCRIPT["questions"][question]["second"]}), table)


class PracticeModel(BaseChatModel):
    """Plays the part of the model, one fixed step at a time."""

    @property
    def _llm_type(self):
        return "practice"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        question = next(m.text for m in messages if m.type == "human")
        step = sum(m.type == "tool" for m in messages)
        steps = SCRIPT["questions"][question]["steps"]
        calls = [{**steps[step], "id": f"step-{step}"}] if step < len(steps) else []
        message = AIMessage("" if calls else "Done.", tool_calls=calls)
        return ChatResult(generations=[ChatGeneration(message=message)])
