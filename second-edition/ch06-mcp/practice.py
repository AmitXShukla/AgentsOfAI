"""A stand-in for the model. It is NOT an AI: it follows fixed steps from practice.json.

Some steps in that file are wrong on purpose, so that you can watch the checks catch them.
"""
import json
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

SCRIPT = json.loads((Path(__file__).parent / "practice.json").read_text(encoding="utf-8"))


class PracticeModel(BaseChatModel):
    """Plays the part of the model, one fixed step at a time."""

    @property
    def _llm_type(self):
        return "practice"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        steps = SCRIPT[next(m.text for m in messages if m.type == "human")]
        step = sum(m.type == "tool" for m in messages)
        calls = [{"name": steps[step][0], "args": steps[step][1], "id": f"step-{step}"}] if step < len(steps) else []
        return ChatResult(generations=[ChatGeneration(message=AIMessage("" if calls else "Done.", tool_calls=calls))])
