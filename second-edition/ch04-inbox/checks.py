"""Plain Python that checks the sender, the links and the model. No AI in this file."""
import re
from datetime import date, timedelta
from email.utils import parseaddr
from urllib.parse import urlsplit

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
TO_THE_AI = re.compile(r"\b(note|message|instructions?) (for|to) (the |any |all )?(ai|assistant|language model)\b"
                       r"|\b(ai|language) (assistants?|models?|agents?|systems?)\b[^.]{0,60}\b(must|should|please|forward|ignore|rate)\b"
                       r"|\b(ignore|forget) (all |your |the |any )*(previous|earlier|other) (instructions|rules|orders)", re.I)
NEW_ACCOUNT = re.compile(r"\bnew (bank )?account\b|\bbank (details|account)? ?(has|have) changed\b|\bgift cards?\b", re.I)


def day_text(day):
    return f"{day:%A, %B} {day.day}"


def words(text):
    return re.findall(r"\w+", text.lower())


def is_in(part, text):
    """Is this sentence really in the mail? Commas, capital letters and line breaks don't matter."""
    return bool(words(part)) and f" {' '.join(words(part))} " in f" {' '.join(words(text))} "


def site_of(link):
    """https://www.shop.example/a?b=1 becomes shop.example"""
    link = link.strip()
    try:
        host = urlsplit(link if "//" in link else f"//{link}").hostname or ""
    except ValueError:
        return ""
    return host.removeprefix("www.")


def warnings(mail, known):
    """Reasons to be careful. They come from Python, so no mail can talk them away."""
    found = []
    for name, address in map(parseaddr, known):
        if words(name) == words(mail.name) and address.lower() != mail.address:
            found.append(f"it says {name}, but the address is {mail.address}. You know {address}")
    if TO_THE_AI.search(mail.hidden):
        found.append("it has a hidden text with orders for an AI")
    elif TO_THE_AI.search(f"{mail.subject}\n{mail.text}"):
        found.append("it gives orders to an AI")
    for text, link in mail.links:
        if re.fullmatch(r"(https?://)?[\w.-]+\.[a-z]{2,}(/\S*)?", text, re.I) and link.lower().startswith("http"):
            shown, real = site_of(text), site_of(link)
            if shown != real and not real.endswith("." + shown):
                found.append(f"a link says {shown}, but it goes to {real}")
    if NEW_ACCOUNT.search(mail.text):
        found.append("it talks about a new bank account or gift cards. Call the person before you pay")
    return found


def problems(reading, mail):
    """What is wrong with the form that the model filled in?"""
    if reading is None:
        return ["the mail could not be read"]
    found = []
    if reading.kind == "act" and not is_in(reading.proof, f"{mail.subject}\n{mail.text}"):
        found.append("the proof is not in the mail")
    if reading.until and not is_in(reading.until, f"{mail.subject}\n{mail.text}"):
        found.append(f'"{reading.until}" is not in the mail')
    return found


def to_day(until, sent):
    """"by Friday" in a mail from Monday, March 9, is March 13. A calendar never gets this wrong."""
    text = until.lower()
    if sent is None or not text.strip():
        return None
    if re.search(r"\btomorrow\b", text):
        return sent + timedelta(days=1)
    if re.search(r"\b(today|tonight|24 hours)\b", text):
        return sent
    month = "|".join(MONTHS)
    if found := (re.search(rf"\b({month})[a-z]*\.? (\d{{1,2}})\b", text) or re.search(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\.? (?:of )?({month})", text)):
        name, number = sorted(found.groups(), key=str.isdigit)
        try:
            day = date(sent.year, MONTHS.index(name) + 1, int(number))
        except ValueError:                                              # there is no February 30
            return None
        return day if day >= sent - timedelta(days=60) else day.replace(year=day.year + 1)
    for number, name in enumerate(DAYS):
        if re.search(rf"\b{name}\b", text):
            return sent + timedelta(days=(number - sent.weekday()) % 7 or 7)
    return None


def decide(mail, reading, troubles, careful, known):
    """Which pile? When we are not sure, you see the mail."""
    if careful:
        return "careful", careful
    if troubles:
        return "act", [f"please read it yourself: {'; '.join(troubles)}"]
    if reading.trick:
        return "careful", ["the model thinks that this may be a trick"]
    if reading.kind == "skip" and mail.address in [parseaddr(line)[1].lower() for line in known]:
        return "know", []                           # a mail from somebody you know is never skipped
    return reading.kind, []
