"""Writes the page that you read. Text from customers is shown as plain text, never as code."""
from html import escape
from pathlib import Path

STYLE = """body{font:17px/1.55 "Segoe UI",Roboto,Helvetica,Arial,sans-serif;max-width:860px;margin:0 auto;padding:18px;color:#1f2233}
h1,h2,h3{color:#34388f;line-height:1.2}h2{border-bottom:2px solid #e3a21a;padding-bottom:4px;margin-top:34px}h3{margin:0 0 4px}
.card{border:1px solid #dfe2f2;border-radius:10px;padding:14px 18px;margin:14px 0}.small{color:#5f6378;font-size:15px}
.waiting{border:2px solid #e3a21a;background:#fdf6e6}.warn{background:#fbe6b8;padding:6px 10px;margin:8px 0}
.reply{background:#e6f6ec;border-radius:8px;padding:8px 14px;margin:10px 0;white-space:pre-line}
.count{background:#eceefa;border-radius:10px;padding:10px 16px}
blockquote{border-left:4px solid #e3a21a;background:#f8f9fd;margin:10px 0 0;padding:6px 14px}"""
TITLES = {"waiting": "Needs your yes", "owner": "Please answer these yourself", "check": "Please check first", "ready": "Ready to copy"}


def card(message, case, question, settings):
    parts = [f"<h3>{message['number']}. {escape(message['name'])}</h3>", f'<div class="small">{escape(message["text"])}</div>']
    if question:
        order = case["order"]
        parts.append(f'<div class="warn"><b>{escape(question)}</b><br>Arrived on {order["arrived"]}. '
                     f'Paid by {escape(order["mail"])}. {"The customer says that it arrived broken." if case["broken"] else ""}</div>')
        return f'<div class="card waiting">{"".join(parts)}</div>'
    if case["state"] == "owner":
        parts.append(f'<div class="warn">{escape(case["reason"][:1].upper() + case["reason"][1:])}</div>')
    parts += [f'<div class="warn">{escape(problem[:1].upper() + problem[1:])}.</div>' for problem in case.get("problems", [])]
    if case.get("reply"):
        first = message["name"].split()[0]
        parts.append(f'<div class="reply">Hello {escape(first)},\n\n{escape(case["reply"])}\n\n{escape(settings["owner"])}, {escape(settings["shop"])}</div>')
    if case.get("draft"):
        parts.append(f'<blockquote>Help guide: {escape(case["draft"]["quote"])}</blockquote>')
    return f'<div class="card">{"".join(parts)}</div>'


def write_page(settings, cases):
    """cases: a list of (message, case, question)"""
    piles = {name: [] for name in TITLES}
    for message, case, question in cases:
        if case:
            piles["waiting" if question else case["state"]].append(card(message, case, question, settings))
    done = sum(map(len, piles.values()))
    parts = [f"<h1>{escape(settings['shop'])}, {settings['today']:%B} {settings['today'].day}</h1>",
             f'<p class="count"><b>{len(cases)} messages came in, and {done} are on this page.</b> Nothing was sent.</p>']
    for name, cards in piles.items():
        if cards:
            parts += [f"<h2>{TITLES[name]} ({len(cards)})</h2>", *cards]
    Path(settings["page"]).write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        f"<title>{escape(settings['shop'])}</title><style>{STYLE}</style>{''.join(parts)}</html>", encoding="utf-8")
    lines = [f"{TITLES[name] + ':':<30}{len(cards)}" for name, cards in piles.items()] + [f"{'Saved as:':<30}{settings['page'].name}"]
    if piles["waiting"]:
        lines.append("To answer the questions, run: python agent.py --waiting")
    return "\n".join(lines)
