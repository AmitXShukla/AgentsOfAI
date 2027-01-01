"""Two ways to search the real internet. Both are slow on purpose, and both have rules. Read the chapter first."""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from library import Page

WAIT = 1                                # seconds between two questions to a website


def get_json(address, headers, body=None):
    time.sleep(WAIT)
    data = json.dumps(body).encode() if body else None
    request = urllib.request.Request(address, data=data, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=60) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        reason = {401: "the key is wrong", 429: "too many questions. Wait a few minutes", 432: "your free searches are used up"}
        raise SystemExit(f"The search website says no: {reason.get(error.code, f'error {error.code}')}.") from None


class Wikipedia:
    """No account and no key. But Wikipedia wants to know who is asking."""

    def __init__(self, contact, language="en", get=get_json):
        if not contact:
            raise SystemExit("Wikipedia asks programs for a contact. Add --contact with your mail address or your website.")
        self.address = f"https://{language}.wikipedia.org/w/api.php?"
        self.headers, self.get = {"User-Agent": f"research-agent-example/1.0 ({contact})"}, get

    def ask(self, **values):
        values = {"action": "query", "format": "json", "formatversion": 2, **values}
        return self.get(self.address + urllib.parse.urlencode(values), self.headers).get("query", {})

    def search(self, text, count=4):
        found = self.ask(list="search", srsearch=text, srlimit=count).get("search", [])
        pages = [self.open(item["title"]) for item in found]
        return [page for page in pages if page.text]

    def open(self, title):
        page = (self.ask(prop="extracts|info", inprop="url", explaintext=1, titles=title).get("pages") or [{}])[0]
        return Page(page.get("title", title), page.get("fullurl", ""), page.get("touched", "")[:10], page.get("extract", ""))


class Tavily:
    """Searches the whole web. It needs a free key, in a setting with the name TAVILY_API_KEY."""

    def __init__(self, key=None, get=get_json):
        key = key or os.environ.get("TAVILY_API_KEY")
        if not key:
            raise SystemExit("There is no key. Get a free one from tavily.com, and put it into TAVILY_API_KEY.")
        self.headers, self.get = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}, get

    def search(self, text, count=4):
        body = {"query": text[:400], "max_results": count, "include_raw_content": "text", "include_published_date": True}
        found = self.get("https://api.tavily.com/search", self.headers, body).get("results", [])
        return [Page(item.get("title") or item["url"], item["url"], (item.get("published_date") or "")[:10],
                     item.get("raw_content") or item.get("content") or "") for item in found]
