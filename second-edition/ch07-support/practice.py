"""A stand-in for the model. It is NOT an AI: it reads its answers from practice.json.

Some answers in that file are wrong on purpose, so that you can watch the checks catch them.
"""
import json
from pathlib import Path

from reader import Answer, Same, Wish

SCRIPT = json.loads((Path(__file__).parent / "practice.json").read_text(encoding="utf-8"))


class PracticeReader:
    def wish(self, message):
        return Wish(**SCRIPT[message["number"]]["wish"])

    def answer(self, message, parts, shop, problems=()):
        answers = SCRIPT[message["number"]]["answers"]
        return Answer(**answers[-1 if problems else 0])

    def same(self, quote, reply, asks):
        return Same(same="yes, we send to Norway" not in reply)
