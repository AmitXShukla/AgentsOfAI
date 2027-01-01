"""An MCP server for a calendar file (.ics). It can only look.

python calendar_server.py home/calendar.ics
"""
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

import icalendar
import recurring_ical_events
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

FILE = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "home" / "calendar.ics")
MOST_DAYS = 31

server = MCPServer("calendar", log_level="WARNING")
only_look = ToolAnnotations(read_only_hint=True)


def here(moment):
    """A time from another part of the world becomes a time on this computer."""
    return moment.astimezone().replace(tzinfo=None) if moment.tzinfo else moment


def events_of(day, calendar):
    """[(start, end, name, busy)] for one day. Events that come back every week are included."""
    found, morning = [], datetime.combine(day, time())
    night = morning + timedelta(days=1)
    for event in recurring_ical_events.of(calendar).between(day - timedelta(days=1), day + timedelta(days=2)):
        start, end = event["DTSTART"].dt, event.end
        if not isinstance(start, datetime):             # the whole day
            start, end = datetime.combine(start, time()), datetime.combine(end, time())
        start, end = here(start), here(end)
        if start < night and (end > morning or start == end == morning):       # at least a part of it is on this day
            name = " in ".join(str(event[part]) for part in ("SUMMARY", "LOCATION") if event.get(part))
            found.append((max(start, morning), min(end, night), name, event.get("TRANSP") != "TRANSPARENT"))
    return sorted(found)


def days_between(first_day, last_day):
    first, last = date.fromisoformat(first_day), date.fromisoformat(last_day)
    return [first + timedelta(days=number) for number in range(min((last - first).days + 1, MOST_DAYS))]


def open_calendar():
    return icalendar.Calendar.from_ical(FILE.read_bytes())


@server.tool(annotations=only_look)
def events(first_day: str, last_day: str) -> str:
    """List all events from the first day to the last day. Write the days like 2026-03-14."""
    try:
        days, calendar, lines = days_between(first_day, last_day), open_calendar(), []
    except ValueError:
        return "Not yet. Write the days like 2026-03-14."
    for day in days:
        for start, end, name, _ in events_of(day, calendar):
            when = "the whole day" if end - start == timedelta(days=1) else f"{start:%H:%M} to {end:%H:%M}"
            lines.append(f"{day:%A, %B} {day.day}, {when}: {name}")
    return "\n".join(lines) or "There are no events on these days."


@server.tool(annotations=only_look)
def free_time(first_day: str, last_day: str, start: str = "08:00", end: str = "20:00", hours: float = 1) -> str:
    """Find free time between two times of the day, such as 09:00 and 17:00. hours: how long it must be.
    Write the days like 2026-03-14."""
    try:
        days, calendar, lines = days_between(first_day, last_day), open_calendar(), []
        opens, closes = time.fromisoformat(start), time.fromisoformat(end)
    except ValueError:
        return "Not yet. Write the days like 2026-03-14 and the times like 09:00."
    for day in days:
        begin, stop = datetime.combine(day, opens), datetime.combine(day, closes)
        for busy_from, busy_to, _, busy in [*events_of(day, calendar), (stop, stop, "", True)]:
            if busy and min(busy_from, stop) - begin >= timedelta(hours=hours):
                lines.append(f"{day:%A, %B} {day.day}: free from {begin:%H:%M} to {min(busy_from, stop):%H:%M}")
            if busy:
                begin = max(begin, busy_to)
    return "\n".join(lines) or f"There is no free time of {hours:g} hours on these days."


if __name__ == "__main__":
    server.run()
