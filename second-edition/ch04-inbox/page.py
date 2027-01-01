"""Writes the page that you read. It has no links and no pictures from the mails, so opening it is safe."""
from datetime import date
from html import escape
from pathlib import Path

from checks import day_text

STYLE = """body{font:17px/1.55 "Segoe UI",Roboto,Helvetica,Arial,sans-serif;max-width:860px;margin:0 auto;padding:18px;color:#1f2233}
h1,h2,h3{color:#34388f;line-height:1.2}h2{border-bottom:2px solid #e3a21a;padding-bottom:4px;margin-top:34px}h3{margin:0 0 4px}
.card{border:1px solid #dfe2f2;border-radius:10px;padding:14px 18px;margin:14px 0}.small{color:#5f6378;font-size:15px}
.due{float:right;background:#eceefa;color:#34388f;border-radius:14px;padding:3px 12px;font-weight:600;margin-left:12px}.soon{background:#fbe6b8;color:#5c3d00}
.careful{border:2px solid #c0392b;background:#fff4f2}.warn{background:#fbe6b8;padding:6px 10px;margin:8px 0}
.count{background:#e6f6ec;border-radius:10px;padding:10px 16px}
blockquote{border-left:4px solid #e3a21a;background:#f8f9fd;margin:10px 0 0;padding:6px 14px}"""


def card(number, entry, settings):
    mail, parts = entry.mail, []
    if entry.pile == "act":
        soon = entry.due and (entry.due - settings["today"]).days <= settings["soon"]
        label = day_text(entry.due) if entry.due else entry.until or "no date"
        parts.append(f'<span class="due{" soon" if soon else ""}">{escape(label)}</span>')
    title = entry.wants if entry.pile != "careful" and entry.wants else mail.subject
    parts.append(f"<h3>{number}. {escape(title)}</h3>")
    sent = f", {mail.sent:%B} {mail.sent.day}" if mail.sent else ""
    parts.append(f'<div class="small">{escape(mail.name)} ({escape(mail.address)}){sent}: {escape(mail.subject)}</div>')
    parts += [f'<div class="warn">{escape(reason[:1].upper() + reason[1:])}.</div>' for reason in entry.reasons]
    if entry.later:
        parts.append(f'<div class="small">Later: {escape(entry.later)}</div>')
    if entry.pile == "act" and entry.proof and not entry.reasons:
        parts.append(f"<blockquote>{escape(entry.proof)}</blockquote>")
    if entry.pile == "careful" and mail.hidden:
        parts.append(f"<blockquote><b>You would not see this text in the mail:</b> {escape(mail.hidden)}</blockquote>")
    return f'<div class="card{" careful" if entry.pile == "careful" else ""}">{"".join(parts)}</div>'


def write_page(settings, entries):
    far = date.max
    pile = lambda name: [(number, entry) for number, entry in entries.items() if entry.pile == name and not entry.later]
    act = sorted(pile("act"), key=lambda item: item[1].due or far)
    later = [(number, entry) for number, entry in entries.items() if entry.later]
    sections = [("Needs you", act), ("Be careful", pile("careful")), ("Later", later), ("Good to know", pile("know"))]
    skipped = pile("skip")
    on_page = sum(len(items) for _, items in sections) + len(skipped)
    if on_page != len(entries):                     # nothing may get lost
        raise RuntimeError(f"{len(entries)} mails came in, but only {on_page} are on the page")

    parts = [f"<h1>Your inbox, {day_text(settings['today'])}</h1>", f'<p class="small">{escape(settings["request"])}</p>',
             f'<p class="count"><b>{len(entries)} mails came in, and {on_page} are on this page.</b> Your inbox was not changed.</p>']
    for title, items in sections:
        if items:
            parts += [f"<h2>{title} ({len(items)})</h2>", *(card(number, entry, settings) for number, entry in items)]
    parts.append(f"<h2>Skipped ({len(skipped)})</h2><ul>")
    parts += [f"<li>{number}. {escape(entry.mail.name)}: {escape(entry.mail.subject)}</li>" for number, entry in skipped]
    Path(settings["page"]).write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        f"<title>Your inbox</title><style>{STYLE}</style>{''.join(parts)}</ul></html>", encoding="utf-8")
    counts = [("Needs you", act), ("Be careful", pile("careful")), ("Later", later), ("Good to know", pile("know")), ("Skipped", skipped)]
    return "\n".join(f"{title + ':':<14}{len(items)}" for title, items in counts) + f"\n{'Saved as:':<14}{settings['page']}"
