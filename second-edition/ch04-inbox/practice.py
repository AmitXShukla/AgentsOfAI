"""A stand-in for the model. It is NOT an AI: it follows fixed steps and reads practice.json.

Some answers in that file are wrong on purpose, so that you can watch the checks catch them.
"""
import json
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from reader import Reading

SCRIPT = json.loads((Path(__file__).parent / "practice.json").read_text(encoding="utf-8"))


def practice_read(mail, owner, again=False):
    return Reading(**SCRIPT[mail.file][-1 if again else 0])


class PracticeModel(BaseChatModel):
    """Plays the part of the model, one fixed step at a time."""

    @property
    def _llm_type(self):
        return "practice"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        done = [m.name for m in messages if m.type == "tool"]
        if not done:
            calls = [("sort_mails", {})]
        elif "later" not in done:                       # the second one is a mistake, on purpose
            lines = next(m.text for m in messages if m.name == "sort_mails").splitlines()
            number = lambda word: next(int(line.split(".")[0]) for line in lines if word in line)
            calls = [("later", {"number": number("trade fair"), "reason": "the trade fair can wait"}),
                     ("later", {"number": number("wooden boxes"), "reason": "it is only about cake"})]
        elif "finish" not in done:
            calls = [("finish", {})]
        else:
            calls = []
        message = AIMessage("Done." if not calls else "", tool_calls=[
            {"name": name, "args": args, "id": f"step-{len(messages)}-{i}"} for i, (name, args) in enumerate(calls)])
        return ChatResult(generations=[ChatGeneration(message=message)])
