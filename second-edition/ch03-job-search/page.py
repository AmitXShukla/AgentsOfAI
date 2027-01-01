"""Writes the page that you read in the morning. It has no button that sends anything."""
from datetime import date
from html import escape
from pathlib import Path

STYLE = """body{font:17px/1.55 "Segoe UI",Roboto,Helvetica,Arial,sans-serif;max-width:860px;margin:0 auto;padding:18px;color:#1f2233}
h1,h2,h3{color:#34388f;line-height:1.2}h2{border-bottom:2px solid #e3a21a;padding-bottom:4px;margin-top:34px}h3{margin:0 0 4px}
.card{border:1px solid #dfe2f2;border-radius:10px;padding:14px 18px;margin:14px 0}.small{color:#5f6378;font-size:15px}
table{border-collapse:collapse;width:100%;margin:10px 0}td{border-bottom:1px solid #e4e7f6;padding:6px 8px;vertical-align:top;width:50%}
.proven{background:#e6f6ec}.check{background:#fbe6b8}.missing{background:#ffe3e3}
.note{white-space:pre-wrap;background:#f8f9fd;border-left:4px solid #e3a21a;padding:10px 14px;margin:10px 0}.warn{background:#fbe6b8;padding:6px 10px}"""


def pay_text(opening):
    amounts = [f"{pay:,.0f}" for pay in (opening.get("pay_from"), opening.get("pay_to")) if pay]
    return f"{' to '.join(dict.fromkeys(amounts))} a {opening.get('pay_per') or 'year'}" if amounts else "pay is not shown"


def title_line(item):
    opening = item["opening"]
    name = escape(f"{item['number']}. {opening['title']}" + (f", {opening['company']}" if opening["company"] else ""))
    if item["link"].startswith("https://"):
        name = f'<a href="{escape(item["link"])}">{name}</a>'
    return name


def card(item):
    opening = item["opening"]
    place = {"yes": "from home", "partly": f"{opening.get('place')}, some days at home"}.get(
        opening.get("remote"), opening.get("place") or "place not clear")
    parts = [f"<h3>{title_line(item)}</h3>", f'<p class="small">{escape(place)} | {escape(pay_text(opening))} | {escape(item["file"])}</p>']
    parts += [f'<p class="warn">Please check: {escape(reason)}</p>' for reason in item["reasons"]]
    if item["needs"]:
        words = {"check": "Is this a proof?", "missing": "Not in your resume"}
        rows = [f'<tr class="{need["state"]}"><td>{escape(need["need"])}</td>'
                f'<td>{escape(" ".join([words.get(need["state"], ""), need["proof"]]).strip())}</td></tr>' for need in item["needs"]]
        parts.append(f"<table>{''.join(rows)}</table>")
    if item["note"]:
        parts.append(f'<div class="note">{escape(item["note"])}</div>')
        parts += [f'<p class="warn">Please check the note: {escape(problem)}</p>' for problem in item["note_problems"]]
    return f'<div class="card">{"".join(parts)}</div>'


def write_page(path, memory, wishes):
    new = memory.all("new")
    piles = {pile: [item for item in new if item["pile"] == pile] for pile in ("good", "check", "no")}
    piles["good"].sort(key=lambda item: -sum(need["state"] == "proven" for need in item["needs"]) / len(item["needs"]))
    sent = [item for item in memory.all() if item["status"] == "sent"]

    parts = [f"<h1>Job openings, {date.today():%d %B %Y}</h1>", f'<p class="small">{escape(wishes["request"])}</p>']
    parts += [f"<h2>Good for you ({len(piles['good'])})</h2>", *map(card, piles["good"])]
    parts += [f"<h2>Please check ({len(piles['check'])})</h2>", *map(card, piles["check"])]
    if older := [item for item in memory.all("shown") if item["pile"] != "no"]:
        parts += [f"<h2>Still open from the last days ({len(older)})</h2>", *map(card, older)]
    parts.append(f"<h2>Not for you ({len(piles['no'])})</h2><ul>")
    parts += [f"<li>{title_line(item)}: {escape('; '.join(item['reasons']))}</li>" for item in piles["no"]]
    parts.append("</ul>")
    if sent:
        parts.append("<h2>Waiting for an answer</h2><ul>")
        for item in sent:
            days = (date.today() - date.fromisoformat(item["status_day"])).days
            parts.append(f"<li>{title_line(item)}: you wrote {days} days ago</li>")
        parts.append("</ul>")
    Path(path).write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                          f"<title>Job openings</title><style>{STYLE}</style>{''.join(parts)}</html>", encoding="utf-8")
    return (f"Good for you:  {len(piles['good'])}\nPlease check:  {len(piles['check'])}\nNot for you:   {len(piles['no'])}\n"
            f"Saved as:      {path}")
