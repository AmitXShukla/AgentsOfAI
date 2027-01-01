"""Gets new job openings from Arbeitnow, a job board with a free public API. Run it once a day, not more.

python fetch.py "data analyst"              saves new openings in my_openings
python fetch.py --wishes my_wishes.toml     takes the words and the folder from your wishes
"""
import argparse
import json
import re
import time
import tomllib
import urllib.request
from pathlib import Path

from bs4 import BeautifulSoup

ADDRESS = "https://www.arbeitnow.com/api/job-board-api?page={page}"
PAGES = 3                               # be polite: three pages are enough for one day


def get_page(page):
    request = urllib.request.Request(ADDRESS.format(page=page), headers={"User-Agent": "job-openings-example/1.0"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        return json.load(answer)["data"]


def fits(job, search):
    """All the words must be in the title."""
    return all(word in job["title"].lower() for word in search.lower().split())


def save_job(job, folder):
    """Save one opening as plain text. Give back False if we have it already."""
    name = re.sub(r"[^a-z0-9]+", "-", str(job["slug"]).lower()).strip("-")[:80]
    file = Path(folder) / f"arbeitnow-{name}.txt"
    if file.exists():
        return False
    text = BeautifulSoup(job["description"], "html.parser").get_text("\n", strip=True)
    home = "Remote" if job.get("remote") else "Not remote"
    file.write_text(f"{job['title']}\n{job['company_name']}\n{job.get('location', '')}. {home}\n"
                    f"{job['url']}\nFound on Arbeitnow.com\n\n{text}\n", encoding="utf-8")
    return True


def fetch(search, folder, get=get_page, wait=2):
    Path(folder).mkdir(exist_ok=True)
    saved = 0
    for page in range(1, PAGES + 1):
        jobs = get(page)
        saved += sum(save_job(job, folder) for job in jobs if fits(job, search))
        if not jobs:
            break
        time.sleep(wait)
    return saved


if __name__ == "__main__":
    words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    words.add_argument("search", nargs="?", default="")
    words.add_argument("--wishes")
    chosen = words.parse_args()
    folder, search = Path("my_openings"), chosen.search
    if chosen.wishes:
        wishes = tomllib.loads(Path(chosen.wishes).read_text(encoding="utf-8"))
        folder, search = Path(chosen.wishes).parent / wishes["openings"], search or wishes["search"]
    if not search:
        raise SystemExit('Tell me what to look for, for example: python fetch.py "data analyst"')
    print(f"{fetch(search, folder)} new openings saved in {folder}")
