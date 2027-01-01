"""Turns what people type into clean values. No AI in this file.

Every function gives back a value, or None. None means "I can't read this".
"""
import re
from datetime import date, datetime, time, timedelta

DAY_FORMATS = ["%Y-%m-%d", "%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y"]
YES = {"yes", "y", "x", "ok", "paid", "done", "true", "✓"}
NO = {"no", "n", "not yet", "open", "unpaid", "false"}


def read_number(cell):
    """45, "$45", "45/h", "1,250.50" and "12,5" are all fine."""
    if isinstance(cell, (int, float)) and not isinstance(cell, bool):
        return float(cell)
    text = re.sub(r"[$€£\s]|USD|/h(ou)?r?$", "", str(cell), flags=re.I)
    if re.fullmatch(r"-?\d+,\d{1,2}", text):            # 12,5 is how many countries write 12.5
        text = text.replace(",", ".")
    if re.fullmatch(r"-?(\d+|\d{1,3}(,\d{3})+)(\.\d+)?", text):
        return float(text.replace(",", ""))
    return None


def read_hours(cell):
    """2.5, "2,5", "2h30", "2 hrs", "1:30", "45 min" and "1 1/2" are all fine."""
    if isinstance(cell, time):                          # Excel turned 1:30 into a time of day
        return cell.hour + cell.minute / 60
    if isinstance(cell, timedelta):
        return cell.total_seconds() / 3600
    text = str(cell).strip().lower().replace("½", " 1/2")
    if found := re.fullmatch(r"(\d+)\s*(?::|h)\s*([0-5]\d)(\s*m(in)?)?", text):
        return int(found[1]) + int(found[2]) / 60
    if found := re.fullmatch(r"(\d+)\s*min(utes)?", text):
        return int(found[1]) / 60
    if found := re.fullmatch(r"(\d*)\s*1/2(\s*h(ours?|rs?)?)?", text):
        return int(found[1] or 0) + 0.5
    return read_number(re.sub(r"\s*h(ours?|rs?)?$", "", text))


def read_day(cell, year=None, day_first=False):
    if isinstance(cell, datetime):
        return cell.date()
    if isinstance(cell, date):
        return cell
    text = " ".join(str(cell).replace(",", " ").replace(".", " ").split())
    text = re.sub(r"^(mon|tue|wed|thu|fri|sat|sun)[a-z]*\s+", "", text, flags=re.I)
    if year and not re.search(r"\d{4}", text):          # "March 3" has no year
        text += f"/{year}" if "/" in text else f" {year}"
    for form in [*DAY_FORMATS, "%d/%m/%Y" if day_first else "%m/%d/%Y"]:
        try:
            return datetime.strptime(text, form).date()
        except ValueError:
            pass
    return None


def read_yes_no(cell):
    text = str(cell).strip().lower()
    return "yes" if text in YES else "no" if text in NO else None


def read_text(cell):
    return " ".join(str(cell).split())


def show_results(results, most=5):
    """The first lines of a result, such as "Bob: 33"."""
    lines = [f"{label}: {show(value)}" if label else show(value) for label, value in results[:most]]
    return lines + ([f"and {len(results) - most} more"] if len(results) > most else [])


def show(value):
    """Numbers without a long tail: 54.0 becomes 54, and 1234.5 becomes 1,234.50."""
    if not isinstance(value, float):
        return str(value)
    return f"{value:,.0f}" if value == int(value) else f"{value:,.2f}"
