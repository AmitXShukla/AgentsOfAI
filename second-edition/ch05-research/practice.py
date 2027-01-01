"""A stand-in for the model. It is NOT an AI: it follows fixed steps and reads practice.json.

Some answers in that file are wrong on purpose, so that you can watch the checks catch them.
"""
import json
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from reader import Fact, Sentence

SCRIPT = json.loads((Path(__file__).parent / "practice.json").read_text(encoding="utf-8"))


class PracticeReader:
    def plan(self, question):
        return SCRIPT["plan"]

    def read(self, question, page, again=False):
        tries = SCRIPT["questions"][question]["facts"].get(page.title)
        if not tries:
            return Fact(found=False, answer="", quote="")
        answer, quote = tries[-1 if again else 0]
        return Fact(found=True, answer=answer, quote=quote)

    def write(self, question, notes, problem=""):
        return [Sentence(text=text, notes=numbers) for text, numbers in SCRIPT["sentences"][1 if problem else 0]]

    def supports(self, notes, sentence):
        return True


class PracticeModel(BaseChatModel):
    """Plays the part of the model, one fixed step at a time."""

    @property
    def _llm_type(self):
        return "practice"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        part = SCRIPT["questions"][next(m.text for m in messages if m.type == "human")]
        done = [m for m in messages if m.type == "tool"]
        searches = sum(m.name == "search" for m in done)
        if not done or done[-1].name == "done":
            calls = [("search", {"words": part["searches"][searches]})] if not done or done[-1].text.startswith("Not yet") else []
        elif done[-1].name == "search":
            lines = [line for line in done[-1].text.splitlines() if any(f". {title} |" in line for title in part["read"])]
            calls = [("read", {"number": int(line.split(".")[0])}) for line in lines] or [("done", {})]
        else:
            calls = [("done", {})]
        message = AIMessage("" if calls else "Done.", tool_calls=[
            {"name": name, "args": args, "id": f"step-{len(messages)}-{i}"} for i, (name, args) in enumerate(calls)])
        return ChatResult(generations=[ChatGeneration(message=message)])
