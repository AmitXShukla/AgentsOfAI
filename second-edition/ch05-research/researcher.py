"""Looks for the answer to one small question. Its three methods are the agent's tools."""
from checks import fact_problems

MOST_SEARCHES = 4


class Researcher:
    def __init__(self, small, source, reader, notebook, show=print):
        self.small, self.source, self.reader, self.notebook, self.show = small, source, reader, notebook, show
        self.results, self.already_read, self.searches, self.finished = [], set(), 0, False

    # ---- the three tools ----

    def search(self, words: str) -> str:
        """Search for pages. Use 3 to 6 words that should be on the page."""
        if self.searches >= MOST_SEARCHES:
            return "Not possible. You have searched enough. Call done."
        self.searches += 1
        for page in self.source.search(words):
            if page.address not in [old.address for old in self.results]:
                self.results.append(page)
        new = [f"{number}. {page.title} | {page.site} | {page.day or 'no date'}"
               for number, page in enumerate(self.results, start=1) if number not in self.already_read]
        return "\n".join(new) or "Nothing new. Try other words, or call done."

    def read(self, number: int) -> str:
        """Read one page from the search results. If it answers the question, a note is saved for you."""
        if not 0 < number <= len(self.results):
            return f"There is no page {number}. First call search."
        if number in self.already_read:
            return f"You have read page {number} already."
        self.already_read.add(number)
        page = self.results[number - 1]
        fact = self.reader.read(self.small, page)
        if problems := fact_problems(fact, page, self.small):
            self.show(f"CHECK     {page.site}: {'; '.join(problems)}. Look again")
            fact = self.reader.read(self.small, page, again=True)
            if problems := fact_problems(fact, page, self.small):
                return f"Page {number} gave no clear answer: {'; '.join(problems)}. No note is saved."
        if not fact.found:
            return f"Page {number} does not answer the question."
        self.notebook.add(self.small, {"answer": fact.answer.strip(" ."), "quote": fact.quote.strip(), "title": page.title,
                                       "address": page.address, "site": page.site, "day": page.day})
        return f"Page {number} says: {fact.answer.strip(' .')}. The note is saved."

    def done(self) -> str:
        """Call this when you have notes from two different websites, or when you can't find more."""
        sites = {note["site"] for note in self.notebook.notes(self.small)}
        if len(sites) < 2 and self.searches < 2:
            return f"Not yet. Websites with a note: {len(sites)}. Search once more, with other words."
        self.finished = True
        return "Thank you. You are done."
