"""Answers customers from a help guide, and asks you before any refund. It sends nothing.

python agent.py                                    works on every new message
python agent.py --waiting                          shows the refunds that wait for your yes
python agent.py --settings my_settings.toml        your own shop
"""
import argparse
import sqlite3
import tomllib
from datetime import date
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from checks import DANGER, is_in, problems
from guide import MEANING, Guide
from orders import Orders, open_table
from page import write_page
from reader import SMALL, Reader, check_model

SAMPLE = Path(__file__).parent / "settings.toml"


class Case(TypedDict, total=False):
    """Everything that we know about one message. Each station adds something."""
    message: dict
    kind: str           # question, refund or other
    asks: str
    order: dict
    broken: bool
    parts: list         # the numbers of the parts of the help guide
    draft: dict
    problems: list
    tries: int
    yes: bool
    state: str          # ready, check or owner
    reply: str
    reason: str


class Desk:
    """The stations of the path. Each one gets the case, and gives back what is new."""

    def __init__(self, settings, reader, guide, show=print):
        self.settings, self.reader, self.guide, self.show = settings, reader, guide, show
        self.orders = Orders(settings)

    # ---- the model reads, and Python looks up ----

    def read(self, case):
        text = case["message"]["text"]
        if found := DANGER.search(text):
            return {"kind": "other", "asks": "", "reason": f'the message says "{found[0]}"'}
        wish = self.reader.wish(case["message"])
        if wish is None:
            return {"kind": "other", "asks": "", "reason": "the model could not read this message"}
        order = self.orders.find(wish.order if is_in(wish.order, text) else "", case["message"]["mail"])
        return {"kind": wish.kind, "asks": wish.asks, "order": order or {}, "broken": wish.broken,
                "reason": f"the customer wants: {wish.asks}"}

    # ---- a question ----

    def search(self, case):
        found = self.guide.search(f"{case['message']['text']} {case['asks']}")
        self.show(f"GUIDE     {', '.join(part.title for part in found) or 'nothing'}")
        return {"parts": [part.number for part in found]}

    def answer(self, case):
        parts = [self.guide.parts[number - 1] for number in case["parts"]]
        answer = self.reader.answer(case["message"], parts, self.settings["shop"], case.get("problems", ()))
        if answer and not answer.found:
            return {"draft": {}, "problems": [], "reason": "the help guide has no answer"}
        wrong = problems(answer, parts, case["message"])
        if not wrong:
            same = self.reader.same(answer.quote, answer.reply, case["asks"])
            wrong = [] if same and same.same else ["the reply and the help guide may not say the same"]
        for problem in wrong:
            self.show(f"CHECK     {problem}")
        return {"draft": answer.model_dump() if answer else {}, "problems": wrong, "tries": case.get("tries", 0) + 1}

    # ---- a refund ----

    def rules(self, case):
        order = case["order"]
        why_not = self.orders.why_not(order, case["broken"]) if order else "we can't find this order under your mail address"
        self.show(f"RULES     {why_not or 'the rules allow it'}")
        return {"reason": why_not}

    def ask_owner(self, case):
        """The path stops here until you answer. That can be tomorrow."""
        order = case["order"]
        answer = interrupt(f"Pay back {order['price']} dollars to {order['name']} for order {order['order']}, {order['item']}?")
        return {"yes": answer is True}

    def pay_back(self, case):
        self.orders.pay_back(case["order"])
        self.show(f"PAID BACK {case['order']['price']} dollars to {case['order']['name']}")

    # ---- the end ----

    def finish(self, case):
        """Decide what you see on the page. The words about money come from Python, not from the model."""
        order, draft = case.get("order"), case.get("draft")
        if case.get("yes"):
            send = "You can keep the broken lamp." if case["broken"] else "Please send the lamp back to us in its box."
            return {"state": "ready", "reply": f"We pay back {order['price']} dollars for order {order['order']}. {send}"}
        if case["kind"] == "refund" and case["reason"]:
            return {"state": "ready", "reply": f"I am sorry, we can't pay this back: {case['reason']}."}
        if case["kind"] == "refund":
            return {"state": "owner", "reason": "you said no to the refund"}
        if draft and case["kind"] == "question":
            return {"state": "check" if case["problems"] else "ready", "reply": draft["reply"]}
        return {"state": "owner"}


def after_read(case):
    return {"question": "search", "refund": "rules", "other": "finish"}[case["kind"]]


def after_search(case):
    return "answer" if case["parts"] else "finish"


def after_answer(case):
    return "answer" if case["problems"] and case["tries"] < 2 else "finish"


def after_rules(case):
    return "finish" if case["reason"] else "ask_owner"


def after_owner(case):
    return "pay_back" if case["yes"] else "finish"


def draw_path(desk, memory):
    path = StateGraph(Case)
    for name in ("read", "search", "answer", "rules", "ask_owner", "pay_back", "finish"):
        path.add_node(name, getattr(desk, name))
    path.add_edge(START, "read")
    path.add_conditional_edges("read", after_read, ["search", "rules", "finish"])
    path.add_conditional_edges("search", after_search, ["answer", "finish"])
    path.add_conditional_edges("answer", after_answer, ["answer", "finish"])
    path.add_conditional_edges("rules", after_rules, ["ask_owner", "finish"])
    path.add_conditional_edges("ask_owner", after_owner, ["pay_back", "finish"])
    path.add_edge("pay_back", "finish")
    path.add_edge("finish", END)
    return path.compile(checkpointer=memory)


def place(number):
    """Every message has its own place in the memory."""
    return {"configurable": {"thread_id": str(number)}}


def work(desk, path, messages):
    """Take every message that is new."""
    for message in messages:
        state = path.get_state(place(message["number"]))
        if state.interrupts or state.values.get("state"):
            continue                                    # it waits for the owner, or it is finished
        desk.show(f"\nMESSAGE   {message['number']}. {message['name']}: {message['text']}")
        path.invoke(None if state.values else {"message": message}, place(message["number"]))    # None: go on where it stopped
        case, question = look(path, message["number"])
        desk.show(f"WAITING   {question}" if question else f"{case['state'].upper():<10}{case.get('reply') or case.get('reason')}")


def look(path, number):
    """What do we know about this message, and is there a question for the owner?"""
    state = path.get_state(place(number))
    return state.values, next((stop.value for stop in state.interrupts), "")


def ask_waiting(desk, path, messages, ask):
    """Show the owner every question, and go on from there."""
    for message in messages:
        case, question = look(path, message["number"])
        if question:
            desk.show(f"\nMESSAGE   {message['number']}. {message['name']}: {message['text']}")
            path.invoke(Command(resume=ask(f"QUESTION  {question}")), place(message["number"]))
            case, _ = look(path, message["number"])
            desk.show(f"{case['state'].upper():<10}{case.get('reply') or case.get('reason')}")


def ask_user(text):
    return input(f"{text} (y or n) ").strip().lower() in ("y", "yes")


def open_settings(path=SAMPLE):
    """Read the settings. The other files are in the same folder."""
    settings = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    settings.setdefault("today", date.today())
    for name in ("guide", "orders", "messages", "refunds", "memory", "page"):
        settings[name] = Path(path).parent / settings[name]
    return settings


if __name__ == "__main__":
    words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    words.add_argument("--waiting", action="store_true", help="answer the questions that wait for you")
    words.add_argument("--settings", default=SAMPLE)
    words.add_argument("--model", default=SMALL)
    words.add_argument("--again", action="store_true", help="forget everything, also the refunds, and start fresh")
    words.add_argument("--practice", action="store_true", help="no AI: a stand-in plays its part")
    chosen = words.parse_args()
    settings = open_settings(chosen.settings)

    if chosen.practice:
        from practice import PracticeReader
        print("PRACTICE: a stand-in plays the part of the model. This is not an AI.")
        settings |= {name: settings[name].with_name(f"practice-{settings[name].name}") for name in ("refunds", "memory")}
        reader, guide = PracticeReader(), Guide(settings["guide"], numbers=None)
    else:
        if not chosen.waiting:
            check_model(chosen.model, MEANING)
        reader, guide = Reader(chosen.model), None if chosen.waiting else Guide(settings["guide"])
    if chosen.again or (chosen.practice and not chosen.waiting):
        for name in ("refunds", "memory"):
            settings[name].unlink(missing_ok=True)

    box = sqlite3.connect(settings["memory"], check_same_thread=False)         # the path writes in the background
    desk = Desk(settings, reader, guide)
    path = draw_path(desk, SqliteSaver(box))
    messages = open_table(settings["messages"])
    if chosen.waiting:
        ask_waiting(desk, path, messages, ask_user)
    else:
        work(desk, path, messages)
    print("\n" + write_page(settings, [(message, *look(path, message["number"])) for message in messages]))
    box.close()
