"""Opens copies of mails from a folder. It never talks to a mail server."""
import email
import mailbox
import re
from dataclasses import dataclass, field
from datetime import date
from email import policy
from email.utils import getaddresses, parsedate_to_datetime
from pathlib import Path

from bs4 import BeautifulSoup

HIDDEN = re.compile(r"display:none|visibility:hidden|opacity:0(?![.\d])|font-size:[01](?:\.\d+)?(?:px|pt|em)?(?![\d.])"
                    r"|(?<!background-)color:(?:#fff(?:fff)?\b|white)")


@dataclass
class Mail:
    file: str
    name: str                       # what the sender calls himself. Everybody can write anything here
    address: str
    subject: str
    sent: date | None
    text: str                       # what you would see
    hidden: str = ""                # what is in the mail, but you would not see it
    links: list = field(default_factory=list)       # [(the text of the link, where it really goes)]
    copy_only: bool = False


def open_inbox(folder, owner=""):
    """All .eml files and .mbox files of a folder, the oldest first."""
    found = []
    for path in sorted(Path(folder).iterdir()):
        if path.suffix.lower() == ".eml":
            found.append(read_mail(path.name, path.read_bytes(), owner))
        elif path.suffix.lower() == ".mbox":
            for number, raw in enumerate(mailbox.mbox(path, create=False), start=1):
                found.append(read_mail(f"{path.name}, mail {number}", raw.as_bytes(), owner))
    return found


def read_mail(file, raw, owner=""):
    message = email.message_from_bytes(raw, policy=policy.default)
    name, address = (getaddresses([str(message["From"] or "")]) or [("", "")])[0]
    try:
        sent = parsedate_to_datetime(str(message["Date"])).date()
    except (TypeError, ValueError):
        sent = None
    body = message.get_body(("html", "plain"))
    raw_text = open_body(body)
    if body is not None and body.get_content_type() == "text/html":
        text, hidden, links = what_you_see(raw_text)
    else:
        text, hidden, links = raw_text, "", []
    to = [there.lower() for _, there in getaddresses([str(message["To"] or "")])]
    return Mail(file, name or address, address.lower(), str(message["Subject"] or "(no subject)"), sent, tidy(text), tidy(hidden),
                links, bool(owner) and owner.lower() not in to)


def open_body(body):
    if body is None:
        return ""
    try:
        return body.get_content()
    except (LookupError, UnicodeError):             # an unknown alphabet
        return (body.get_payload(decode=True) or b"").decode("utf-8", errors="replace")


def what_you_see(html):
    """Take the hidden parts out of a mail, and keep them separately."""
    page = BeautifulSoup(html, "html.parser")
    for part in page(["script", "style", "title"]):
        part.decompose()
    hidden = []
    for part in page.find_all(True):
        if part.decomposed:                         # it was inside another hidden part
            continue
        style = re.sub(r"\s", "", str(part.get("style", "")).lower())
        if HIDDEN.search(style) or part.has_attr("hidden"):
            hidden.append(part.get_text(" "))
            part.decompose()
    links = [(" ".join(link.get_text(" ").split()), link["href"]) for link in page.find_all("a", href=True)]
    return page.get_text("\n"), "\n".join(hidden), links


def tidy(text):
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
