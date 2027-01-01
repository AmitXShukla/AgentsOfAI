"""Writes the one page: a short answer, and under it the proof for every sentence."""
from datetime import date
from html import escape
from pathlib import Path

STYLE = """body{font:17px/1.55 "Segoe UI",Roboto,Helvetica,Arial,sans-serif;max-width:860px;margin:0 auto;padding:18px;color:#1f2233}
h1,h2,h3{color:#34388f;line-height:1.2}h2{border-bottom:2px solid #e3a21a;padding-bottom:4px;margin-top:34px}h3{margin:0 0 4px}
.card{border:1px solid #dfe2f2;border-radius:10px;padding:14px 18px;margin:14px 0}.small{color:#5f6378;font-size:15px}
.short{background:#eef0fa;border-radius:10px;padding:10px 20px;font-size:19px}.warn{background:#fbe6b8;padding:6px 10px;margin:8px 0}
blockquote{border-left:4px solid #e3a21a;background:#f8f9fd;margin:10px 0 0;padding:6px 14px}a{color:#34388f}
.out{text-decoration:line-through;color:#c0392b}"""


def marks(sentence):
    return " ".join(f'<a href="#n{number}">[{number}]</a>' for number in sentence.notes)


def source(note):
    name = escape(f"{note['title']}, {note['site']}")
    if note["address"].startswith(("https://", "http://")):
        name = f'<a href="{escape(note["address"])}">{name}</a>'
    return f'{name}, {escape(note["day"] or "no date")}'


def they_agree(finding):
    return not any("don't agree" in warning for warning in finding.warnings)


def card(number, finding):
    sure = "" if they_agree(finding) else "Not sure: "
    parts = [f'<h3 id="n{number}">{number}. {escape(finding.question)}</h3><p><b>{sure}{escape(finding.answer)}</b></p>']
    parts += [f'<div class="warn">{escape(warning)}.</div>' for warning in finding.warnings]
    parts += [f'<blockquote>{escape(note["quote"])}<br><span class="small">{source(note)}</span></blockquote>' for note in finding.notes]
    return f'<div class="card">{"".join(parts)}</div>'


def write_page(path, question, findings, short):
    good, check, out = short
    numbered = list(enumerate(findings, start=1))
    parts = [f"<h1>{escape(question)}</h1>", '<div class="short">']
    parts += [f"<p>{escape(sentence.text)} {marks(sentence)}</p>" for sentence in good]
    parts += [f"<p>{escape(sentence.text)} {marks(sentence)} <b>(please check)</b></p>" for sentence in check]
    if not good and not check:
        parts.append("<p>I have no short answer. Please read the notes below.</p>")
    parts.append("</div>")
    if missing := [finding.question for finding in findings if not finding.notes]:
        parts += ["<h2>What I could not find</h2><ul>", *(f"<li>{escape(text)}</li>" for text in missing), "</ul>"]
    parts += ["<h2>What the pages say</h2>", *(card(number, finding) for number, finding in numbered if finding.notes)]
    if out:
        parts.append("<h2>Thrown out</h2>")
        parts += [f'<p><span class="out">{escape(sentence.text)}</span><br>{escape(problem[:1].upper() + problem[1:])}.</p>' for sentence, problem in out]
    parts.append(f'<p class="small">Written on {date.today()}. Pages change, so look at a source again before you spend money.</p>')
    Path(path).write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                          f"<title>{escape(question)}</title><style>{STYLE}</style>{''.join(parts)}</html>", encoding="utf-8")
    sites = {note["site"] for finding in findings for note in finding.notes}
    return (f"Small questions: {len(findings)}, and {len(missing)} without an answer\nSources used:    {len(sites)} websites\n"
            f"Sentences:       {len(good)} good, {len(check)} to check, {len(out)} thrown out\nSaved as:        {path}")
