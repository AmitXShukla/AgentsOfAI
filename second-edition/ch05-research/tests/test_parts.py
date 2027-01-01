import json

import pytest

import reader
import web
from agent import SAMPLE
from checks import fact_problems, is_in, numbers, says_the_same, sentence_problems, settle
from library import Library, best_parts
from notes import Finding, Notebook
from practice import SCRIPT, PracticeReader
from reader import Fact, Reader, Sentence

LIBRARY = Library(SAMPLE)
GRANT = LIBRARY.pages[0]


def note(answer, site="a.example", day="2026-01-01", quote=""):
    return {"answer": answer, "quote": quote or answer, "title": "T", "address": f"https://{site}/", "site": site, "day": day}


def test_saved_pages_and_search():
    assert GRANT.site == "cityofmerrowbay.example" and GRANT.day == "2026-01-15" and "Contact" not in GRANT.text
    assert LIBRARY.pages[9].day == "" and "AI systems" not in LIBRARY.pages[9].text                # the hidden order is gone
    assert LIBRARY.search("insurance for a bike")[0].title == "Insurance for cargo bikes at work"
    assert LIBRARY.search("xylophone") == [] and LIBRARY.search("") == []


def test_your_own_text_files_work_too(tmp_path):
    (tmp_path / "my page.txt").write_text("Bread costs 3 dollars", encoding="utf-8")
    page = Library(tmp_path).search("bread")[0]
    assert (page.title, page.site, page.day) == ("my page", "my page.txt", "")


def test_a_long_page_is_cut_to_the_useful_parts():
    text = "\n".join(["nothing to see here " * 20] * 40 + ["The grant pays 1,500 dollars"] + ["more nothing " * 20] * 40)
    short = best_parts(text, "How much does the grant pay?", 2000)
    assert "1,500" in short and len(short) <= 2000 and best_parts("short", "x") == "short"
    assert len(best_parts("x" * 9000, "x")) == 7000


def test_quotes_and_numbers():
    assert numbers("Two bikes for 1,500 dollars, 52.5 km") == {"2", "1500", "52.5"}
    assert is_in("the grant PAYS 1,500 dollars", GRANT.text) and not is_in("", GRANT.text) and not is_in("the grant pays 500 dollars", GRANT.text)
    good = Fact(found=True, answer="1,500 dollars", quote="The grant pays 1,500 dollars for each new electric cargo bike.")
    assert fact_problems(good, GRANT, "") == [] and fact_problems(None, GRANT, "") == ["the page could not be read"]
    assert fact_problems(Fact(found=False, answer="", quote=""), GRANT, "") == []
    assert "quote is not" in fact_problems(good.model_copy(update={"quote": "The grant is 1,500 dollars"}), GRANT, "")[0]
    assert "does not show 2000" in fact_problems(good.model_copy(update={"answer": "2,000 dollars"}), GRANT, "")[0]


@pytest.mark.parametrize("question", list(SCRIPT["questions"]))
def test_the_last_practice_reading_passes_all_checks(question):
    for page in LIBRARY.pages:
        assert fact_problems(PracticeReader().read(question, page, again=True), page, question) == [], page.title


def test_sources_that_agree_and_that_do_not():
    assert says_the_same("June 30", "June 30, 2026") and not says_the_same("June 30", "July 1") and not says_the_same("yes", "5")
    assert says_the_same("only with a helmet", "a helmet") and settle([]) == ("", [])
    assert settle([note("5 hours"), note("5 hours", "b.example")]) == ("5 hours", [])
    assert settle([note("5 hours"), note("5 hours")])[1] == ["Only one website says this"]
    answer, warnings = settle([note("1,500", day="2026-01-01"), note("2,500", "c.example", "2026-03-01"), note("1,500", "b.example", "2025-01-01")])
    assert answer == "1,500" and "c.example (2026) says: 2,500" in warnings[0]          # two against one, although the one is newer
    assert settle([note("4,900", day="2024-01-01"), note("5,400", "b.example", "2026-01-01"), note("3,900", "c.example", "")])[0] == "5,400"


def test_every_sentence_needs_a_note():
    findings = [Finding("What does it cost?", [note("5,400 dollars")]), Finding("How far?", [])]
    check = lambda text, *numbers: sentence_problems(Sentence(text=text, notes=numbers), findings, "Should we buy it in 2026?")
    assert check("It costs 5,400 dollars in 2026.", 1) == [] and check("It is nice.") == ["it has no source"]
    assert check("It is nice.", 3) == ["it has no source"] and "3000" in check("You save 3,000 dollars.", 1)[0]


def test_the_notebook_is_a_file(tmp_path):
    book = Notebook(tmp_path / "n.json")
    book.open("Q")["plan"] = ["a"]
    book.add("a", note("é 5"))
    again = Notebook(tmp_path / "n.json")
    assert again.open("Q")["plan"] == ["a"] and again.findings()[0].answer == "é 5" and again.open("Q", again=True)["plan"] == []


def test_the_reader_has_no_tools(ollama):
    ollama.answers = ['{"questions": ["a", " ", "b", "c", "d", "e", "f"]}', "no JSON here", '{"supported": false}', "hm"]
    model = Reader("pretend")
    assert model.plan("Q") == ["a", "b", "c", "d", "e"] and model.read("Q", GRANT) is None
    assert not model.supports("n", "s") and not model.supports("n", "s")
    assert not any(asked.get("tools") for asked in ollama.asked) and all(asked["options"]["num_predict"] for asked in ollama.asked)
    assert "The grant pays 1,500 dollars" in ollama.asked[1]["messages"][0]["content"]


def test_wikipedia():
    asked = []

    def get(address, headers, body=None):
        asked.append((address, headers))
        if "list=search" in address:
            return {"query": {"search": [{"title": "Cargo bike"}, {"title": "Empty"}]}}
        text = "A cargo bike carries things." if "Cargo" in address else ""
        return {"query": {"pages": [{"title": "Cargo bike", "fullurl": "https://en.wikipedia.org/wiki/Cargo_bike", "touched": "2026-12-01T00:00:00Z", "extract": text}]}}

    pages = web.Wikipedia("me@home.example", "en", get).search("cargo bike")
    assert [(page.title, page.site, page.day) for page in pages] == [("Cargo bike", "en.wikipedia.org", "2026-12-01")]
    assert "me@home.example" in asked[0][1]["User-Agent"] and asked[0][0].startswith("https://en.wikipedia.org/w/api.php?action=query")
    with pytest.raises(SystemExit, match="contact"):
        web.Wikipedia("")


def test_tavily(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="free one"):
        web.Tavily()
    sent = []

    def get(address, headers, body):
        sent.append((headers, body))
        return {"results": [{"title": "T", "url": "https://www.a.example/1", "content": "short", "raw_content": None, "published_date": None}]}

    page = web.Tavily("secret", get).search("bike", 3)[0]
    assert (page.site, page.text, page.day) == ("a.example", "short", "") and sent[0][1]["max_results"] == 3
    assert sent[0][0]["Authorization"] == "Bearer secret"


def test_a_website_that_says_no(monkeypatch):
    import io
    import urllib.error
    monkeypatch.setattr(web, "WAIT", 0)

    def refuse(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 429, "x", {}, io.BytesIO())
    monkeypatch.setattr(web.urllib.request, "urlopen", refuse)
    with pytest.raises(SystemExit, match="Wait a few minutes"):
        web.get_json("https://a.example", {})


def test_clear_messages(ollama, monkeypatch):
    monkeypatch.setattr(reader.ollama, "list", reader.ollama.Client().list)
    with pytest.raises(SystemExit, match="ollama pull"):
        reader.check_model(reader.SMALL)
    monkeypatch.setattr(reader.ollama, "list", reader.ollama.Client("http://127.0.0.1:9").list)
    with pytest.raises(SystemExit, match="not running"):
        reader.check_model(reader.SMALL)
