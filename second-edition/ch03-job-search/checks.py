"""Plain Python that checks what the model read and wrote. No AI in this file."""
import re

SMALL_WORDS = set("""a an and any are as at be been by can for from good has have how in is it like more most must not of on or
other our people really similar skills strong such that the them they this time tool to use very want we well who will with
work working years year experience knowledge ability job you your least""".split())
A_YEAR = {"year": 1, "month": 12, "hour": 2080}         # 40 hours in each of 52 weeks
NOT_YET = re.compile(r"\b(not|learn|learning|yet|new to|haven't|never)\b", re.I)
RED_FLAGS = re.compile(r"gift cards?|starter kit|(training|registration|processing) fee", re.I)


def words(text):
    """The words that matter, without their endings. "Dashboards" and "dashboard" are the same."""
    found = re.findall(r"[a-z0-9+#]+", text.lower())
    return {word[:6].rstrip("s") for word in found if word not in SMALL_WORDS and len(word) > 1 and not word[0].isdigit()}


def problems(opening, text):
    """Is every important fact really in the posting?"""
    if opening is None:
        return ["the posting could not be read"]
    found, there = [], words(text)
    for name in ("title", "company"):
        if not words(getattr(opening, name)) <= there or not getattr(opening, name).strip():
            found.append(f"the {name} is not in the posting")
    for pay in (opening.pay_from, opening.pay_to):
        if pay and not pay_is_there(pay, text):
            found.append(f"the pay {pay:,.0f} is not in the posting")
    most = opening.pay_to or opening.pay_from
    if most and not 5000 <= most * A_YEAR[opening.pay_per or "year"] <= 2_000_000:
        found.append(f"{most:,.0f} for one {opening.pay_per or 'year'} can't be right")
    if not opening.place.strip() and opening.remote != "yes":
        found.append("the place is not clear")
    if not opening.must_have:
        found.append("no must-haves found")
    for need in opening.must_have:
        if len(words(need) & there) < 0.7 * len(words(need)):
            found.append(f'"{need}" is not in the posting')
    return found


def pay_is_there(pay, text):
    """72,000 and 72k are both fine for 72000."""
    found = re.findall(r"(\d[\d,]*(?:\.\d+)?)\s?(k\b)?", text, flags=re.I)
    return pay in {float(number.replace(",", "")) * (1000 if k else 1) for number, k in found}


def too_many_years(need, years):
    """The job asks for 7 years and you have 4. No model is needed for that."""
    asked = re.search(r"(\d+)\s*\+?\s*(?:years|yrs)", need, flags=re.I)
    return bool(asked) and int(asked[1]) > years


def deal_breakers(opening, text, wishes):
    """Reasons to say no, however good the job sounds."""
    found = []
    if flag := RED_FLAGS.search(text):
        found.append(f'it talks about a "{flag[0]}". Real employers don\'t ask you for money')
    elif opening.asks_for_money:
        found.append("it asks you for money. Real employers don't")
    here = any(place.lower() in opening.place.lower() for place in wishes["places"])
    if opening.place and not here and not (opening.remote == "yes" and wishes["remote"]):
        found.append(f"the place is {opening.place}")
    most = opening.pay_to or opening.pay_from
    if most and most * A_YEAR[opening.pay_per or "year"] < wishes["lowest_pay"]:
        found.append(f"it pays {most:,.0f} for one {opening.pay_per or 'year'}, and that is not enough")
    return found


def decide(opening, needs, troubles, text, wishes):
    """Three piles: good, check and no. Python counts, so nobody can talk it into a better score."""
    if opening is None:
        return "check", troubles
    if troubles:
        return "check", troubles
    if breakers := deal_breakers(opening, text, wishes):
        return "no", breakers
    proven = sum(need["state"] == "proven" for need in needs)
    maybe = sum(need["state"] == "check" for need in needs)
    enough = wishes["enough"] * len(needs)
    if proven >= enough:
        return "good", []
    if proven + maybe >= enough:
        return "check", ["some proofs are not clear"]
    return "no", [f"your resume proves only {proven} of {len(needs)} must-haves"]


def note_problems(note, opening, needs, resume, name):
    """What is wrong with this note? Above all: does it say something that you can't prove?"""
    found, mine = [], " ".join([*resume, opening.title, opening.company, name]).replace(",", "")
    length = len(note.split())
    if not 30 <= length <= 130:
        found.append(f"it has {length} words. Write 50 to 110")
    if re.search(r"[\[\]{}<>]", note):
        found.append("it has an empty place to fill in, such as [Name]")
    if name not in note:
        found.append(f"it does not end with the name {name}")
    for number in sorted(set(re.findall(r"\d+", note.replace(",", ""))) - set(re.findall(r"\d+", mine))):
        found.append(f"the number {number} is not in the resume")
    claims = [part for part in re.split(r"(?<=[.!?])\s+", note) if not NOT_YET.search(part)]
    for need in needs:
        if need["state"] == "missing" and (words(need["need"]) - words(mine)) & words(" ".join(claims)):
            found.append(f'it talks about "{need["need"]}", and the resume does not show that')
    return found
