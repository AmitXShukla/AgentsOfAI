import asyncio
import importlib
import shutil
import sys
from datetime import date
from pathlib import Path

import pytest
from fastmcp import Client

HERE = Path(__file__).resolve().parents[1]
HOME = HERE / "home"


def load(name, place, monkeypatch):
    """The server module, for another folder or file."""
    monkeypatch.setattr(sys, "argv", [name, str(place)])
    sys.modules.pop(name, None)
    return importlib.import_module(name)


def test_files_can_be_found_and_read(monkeypatch):
    files = load("files_server", HOME / "files", monkeypatch)
    assert files.search("washing machine").splitlines()[0] == "washing-machine-receipt.pdf"
    assert "Warranty: 2 years" in files.read("washing-machine-receipt.pdf") and "rent-contract.md" in files.search("xylophone")


def test_nothing_outside_of_the_folder(monkeypatch, tmp_path):
    (tmp_path / "secret.txt").write_text("secret")
    inside = tmp_path / "in"
    inside.mkdir()
    (inside / "a.txt").write_text("fine")
    try:
        (inside / "link.txt").symlink_to(tmp_path / "secret.txt")
    except OSError:                                     # Windows may not allow it
        pass
    files = load("files_server", inside, monkeypatch)
    assert files.read("a.txt") == "fine"
    for name in ("../secret.txt", str(tmp_path / "secret.txt"), "link.txt", "", ".", "in/../../secret.txt", "~/x"):
        assert "There is no file" in files.read(name), name
    assert files.search("secret") == "Nothing found. The files are: a.txt"


def test_a_note_can_be_added_and_old_ones_stay(monkeypatch, tmp_path):
    shutil.copytree(HOME / "notes", tmp_path / "notes")
    (tmp_path / "notes" / "new notes.md").unlink(missing_ok=True)
    before = {file.name: file.read_bytes() for file in (tmp_path / "notes").iterdir()}
    notes = load("notes_server", tmp_path / "notes", monkeypatch)
    assert "headlamp" in notes.search("gift Nils") and notes.search("xylophone") == "No note has these words."
    notes.add("Buy milk\n# and a big heading")
    notes.add("Buy bread")
    after = {file.name: file.read_bytes() for file in (tmp_path / "notes").iterdir()}
    new = after.pop("new notes.md").decode()
    assert after == before and "Buy milk # and a big heading" in new and "Buy bread" in new


def test_the_calendar(monkeypatch):
    calendar = load("calendar_server", HOME / "calendar.ics", monkeypatch)
    week = calendar.events("2026-03-09", "2026-03-15")
    assert "Friday, March 13, the whole day: Day off" in week and "Friday, March 13, 08:30" not in week     # that week he has a day off
    assert week.count("Day off") == 1
    assert "Tuesday, March 10, 18:30 to 19:30: Swimming" in week                                            # it comes back each week
    assert calendar.free_time("2026-03-10", "2026-03-13", "09:00", "17:00", 2).splitlines() == [
        "Friday, March 13: free from 09:00 to 14:00", "Friday, March 13: free from 14:30 to 17:00"]
    assert "There is no free time of 9 hours" in calendar.free_time("2026-03-13", "2026-03-13", "09:00", "17:00", 9)
    assert "Write the days like" in calendar.events("tomorrow", "Friday") and "times like" in calendar.free_time("2026-03-10", "2026-03-10", "9 am")
    assert len(calendar.days_between("2026-01-01", "2036-01-01")) == 31


def test_times_from_another_part_of_the_world(monkeypatch, tmp_path):
    (tmp_path / "c.ics").write_text("BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:x\nBEGIN:VEVENT\nUID:1\nDTSTAMP:20260101T000000Z\nSUMMARY:Call\n"
                                    "DTSTART:20260310T120000Z\nDTEND:20260310T130000Z\nEND:VEVENT\nBEGIN:VEVENT\nUID:2\nDTSTAMP:20260101T000000Z\n"
                                    "SUMMARY:Night train\nDTSTART:20260311T220000\nDTEND:20260312T060000\nEND:VEVENT\nEND:VCALENDAR\n")
    calendar = load("calendar_server", tmp_path / "c.ics", monkeypatch)
    from datetime import datetime, timezone
    start = datetime(2026, 3, 10, 12, tzinfo=timezone.utc).astimezone()
    assert f"{start:%H:%M} to" in calendar.events("2026-03-09", "2026-03-11")
    assert "free from 06:00 to 09:00" in calendar.free_time("2026-03-12", "2026-03-12", "00:00", "09:00", 1)


@pytest.mark.parametrize("name, tools", [("files_server", {"search": True, "read": True}), ("notes_server", {"search": True, "add": False}),
                                         ("calendar_server", {"events": True, "free_time": True})])
def test_every_server_runs_alone(name, tools):
    """Starts the real program and talks to it, as another app would do."""
    async def look():
        async with Client(HERE / f"{name}.py") as client:
            return {tool.name: tool.annotations.read_only_hint for tool in await client.list_tools()}
    assert asyncio.run(look()) == tools
