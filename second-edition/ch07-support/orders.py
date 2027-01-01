"""The orders, and the refund rules. No AI is in this file."""
import csv
from datetime import date
from pathlib import Path


def open_table(path):
    if not Path(path).exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


class Orders:
    def __init__(self, settings):
        self.settings = settings
        self.orders = open_table(settings["orders"])

    def find(self, number, sender):
        """Find an order, but only if it belongs to the sender of the message."""
        own = [order for order in self.orders if order["mail"].lower() == sender.lower()]
        if not number and len(own) == 1:
            return own[0]
        return next((order for order in own if order["order"] == number), None)

    def why_not(self, order, broken):
        """The reason against a refund, or an empty text."""
        if self.paid_back(order):
            return f"order {order['order']} is already paid back"
        if not order["arrived"]:
            return f"order {order['order']} has not arrived yet"
        days = self.days(order)
        if broken and days <= self.settings["days_if_broken"]:
            return ""
        if order["made_to_order"] == "yes":
            return f"we made order {order['order']} only for you, so we can't take it back"
        if days > self.settings["days_to_return"]:
            return f"order {order['order']} arrived {days} days ago, and the limit is {self.settings['days_to_return']} days"
        return ""

    def days(self, order):
        return (self.settings["today"] - date.fromisoformat(order["arrived"])).days

    def paid_back(self, order):
        return bool(order["paid_back"]) or any(line["order"] == order["order"] for line in open_table(self.settings["refunds"]))

    def pay_back(self, order):
        """Here you would call your bank or your payment company. Our sample writes one line into a file."""
        if self.paid_back(order):                       # never pay twice, whatever happens
            return
        path = Path(self.settings["refunds"])
        new = not path.exists()
        with open(path, "a", encoding="utf-8", newline="") as file:
            lines = csv.writer(file)
            if new:
                lines.writerow(["order", "name", "amount", "day"])
            lines.writerow([order["order"], order["name"], order["price"], self.settings["today"].isoformat()])
