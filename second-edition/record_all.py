"""Records the real scores of every chapter, one after another. The book reads them.

python record_all.py --computer "MacBook Air M3, 16 GB"

Every folder that begins with "ch" and has a record.py takes part, so a new chapter joins by itself.
If one chapter fails, the others go on. Run the same line again, and only the missing parts are recorded.

--small-only        skip the larger model
--only ch02         only this chapter, or a few: --only ch02 ch03
--again ch02        record this chapter once more, although it is finished
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SETTINGS = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}


def find_chapters(only=()):
    chapters = sorted(file.parent for file in HERE.glob("ch*/record.py"))
    wrong = [name for name in only if not any(chapter.name.startswith(name) for chapter in chapters)]
    if wrong:
        raise SystemExit(f"There is no chapter {', '.join(wrong)}. I found: {', '.join(c.name for c in chapters)}")
    return [chapter for chapter in chapters if not only or chapter.name.startswith(tuple(only))]


def not_ready(chapter, words):
    """Give back the reason why this chapter can't start, or an empty text."""
    look = subprocess.run([sys.executable, "record.py", *words, "--check"], cwd=chapter, env=SETTINGS,
                          capture_output=True, encoding="utf-8", errors="replace")
    return (look.stderr.strip().splitlines() or ["it does not start"])[-1] if look.returncode else ""


def record(chapter, words, hours):
    """Run one chapter. Give back what went wrong, or an empty text."""
    try:
        done = subprocess.run([sys.executable, "record.py", *words], cwd=chapter, env=SETTINGS, timeout=hours * 3600)
    except subprocess.TimeoutExpired:
        return f"it needed more than {hours:g} hours, so I stopped it"
    return "see the messages above" if done.returncode else ""


def code_mark(chapter):
    """Changes when somebody changes the code of the chapter."""
    code = b"".join(file.read_bytes().replace(b"\r\n", b"\n") for file in sorted(chapter.glob("*.py")))
    return hashlib.sha256(code).hexdigest()


def code_changed(chapter):
    note = chapter / "results" / "recorded-with.json"
    return note.exists() and json.loads(note.read_text(encoding="utf-8"))["code"] != code_mark(chapter)


def has_results(chapter):
    return any(file.name != "recorded-with.json" for file in (chapter / "results").glob("*"))


def scores(chapter):
    lines = []
    for file in sorted((chapter / "results").glob("score-*.json")):
        result = json.loads(file.read_text(encoding="utf-8"))
        count = " | ".join(f"{number} {name}" for name, number in result["count"].items())
        lines.append(f"    {result['model']}: {count}")
    return lines


if __name__ == "__main__":
    words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    words.add_argument("--computer", required=True, help="your computer in a few words, for the captions")
    words.add_argument("--small-only", action="store_true")
    words.add_argument("--only", nargs="+", default=[], metavar="ch02")
    words.add_argument("--again", nargs="+", default=[], metavar="ch02")
    words.add_argument("--hours", type=float, default=6, help="stop a chapter that needs longer than this")
    chosen = words.parse_args()

    find_chapters(chosen.again)                         # a typing mistake should show now, not at the end of the night
    chapters = find_chapters(chosen.only)
    common = ["--computer", chosen.computer, *(["--small-only"] if chosen.small_only else [])]
    failed = {chapter: reason for chapter in chapters if (reason := not_ready(chapter, common))}
    for chapter, reason in failed.items():
        print(f"{chapter.name} can't start: {reason}")
    if len(failed) == len(chapters):
        raise SystemExit("\nNothing can start. Do what the lines above say, then run this again.")

    try:
        for number, chapter in enumerate(chapters, start=1):
            if chapter in failed:
                continue
            print(f"\n===== {number} of {len(chapters)}: {chapter.name} =====", flush=True)
            again = bool(chosen.again) and chapter.name.startswith(tuple(chosen.again))
            old = code_changed(chapter)
            if again or not has_results(chapter):
                (chapter / "results").mkdir(exist_ok=True)
                (chapter / "results" / "recorded-with.json").write_text(json.dumps({"code": code_mark(chapter)}), encoding="utf-8")
                old = False
            if reason := record(chapter, common + (["--again"] if again else []), chosen.hours):
                failed[chapter] = reason
            if old:
                print(f"The code of {chapter.name} has changed since its scores were recorded. "
                      f"To record it once more, add: --again {chapter.name[:4]}")
    except KeyboardInterrupt:
        raise SystemExit("\nStopped. Run the same line again, and it goes on with the missing parts.") from None

    summary = [f"Computer: {chosen.computer}"]
    for chapter in chapters:
        summary += [f"{chapter.name}: {'NOT FINISHED, ' + failed[chapter] if chapter in failed else 'recorded'}", *scores(chapter)]
    print("\n===== Summary =====\n" + "\n".join(summary))
    (HERE / "record_all.txt").write_text("\n".join(summary) + "\n", encoding="utf-8")
    if failed:
        raise SystemExit(f"\n{len(failed)} of {len(chapters)} chapters are not finished: {', '.join(c.name for c in failed)}. "
                         "Run the same line again to try only the missing parts.")
    print("\nAll chapters are recorded. Now build the book again.")
