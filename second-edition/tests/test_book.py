"""The book as a whole: every link inside the book leads somewhere, and the code of the appendix runs."""
import re
from pathlib import Path

BOOK = Path(__file__).resolve().parents[1] / "book"
PAGES = {page.name: page.read_text(encoding="utf-8") for page in BOOK.glob("*.qmd")}


def test_every_reference_has_a_target():
    targets = set(re.findall(r"\{#((?:sec|fig|tbl)-[\w-]+)", "\n".join(PAGES.values())))
    for name, text in PAGES.items():
        assert set(re.findall(r"@((?:sec|fig|tbl)-[\w-]+)", text)) <= targets, name
        for file in re.findall(r"\]\(([\w/.-]+\.(?:qmd|png|jpg|svg))", text):
            assert (BOOK / file).exists(), f"{name}: {file}"


def test_every_page_is_in_the_table_of_contents():
    contents = (BOOK / "_quarto.yml").read_text(encoding="utf-8")
    assert all(f"- {name}" in contents for name in PAGES)


def test_the_code_of_the_appendix_runs(monkeypatch, capsys):
    import langchain_ollama
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from langchain_core.messages import AIMessage

    class Pretend(GenericFakeChatModel):
        def bind_tools(self, tools, **more):
            return self

    def find_order(number: str) -> str:
        """Find an order."""
        return "It is in the mail."

    answers = iter([AIMessage("", tool_calls=[{"name": "find_order", "args": {"number": "1042"}, "id": "1"}]), AIMessage("In the mail.")])
    monkeypatch.setattr(langchain_ollama, "ChatOllama", lambda **more: Pretend(messages=answers))
    code = re.search(r"\.same-agent\}\n(.*?)\n```", PAGES["autogen.qmd"], re.S)[1]
    exec(code, {"find_order": find_order})
    assert capsys.readouterr().out == "In the mail.\n"
