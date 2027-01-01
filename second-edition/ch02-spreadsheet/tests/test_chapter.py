"""The code in the book must be the code in the files."""
import re
import textwrap
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
CHAPTER = HERE.parent / "book" / "ch02-spreadsheet.qmd"


@pytest.mark.skipif(not CHAPTER.exists(), reason="only the code folder is here")
def test_every_block_in_the_chapter_is_in_its_file():
    blocks = re.findall(r'filename="(.+?)"\}\n(.*?)\n```', CHAPTER.read_text(encoding="utf-8"), re.S)
    assert len(blocks) >= 5
    for name, block in blocks:
        code = (HERE / name).read_text(encoding="utf-8")
        assert any(textwrap.indent(block, " " * spaces) in code for spaces in (0, 4, 8)), f"{name}:\n{block}"


@pytest.mark.skipif(not CHAPTER.exists(), reason="only the code folder is here")
def test_the_run_in_the_chapter_is_the_practice_run():
    from agent import QUESTIONS, ask
    from practice import PracticeModel, practice_second
    from score import sample_table
    lines = []
    ask(QUESTIONS[0], sample_table(), PracticeModel(), practice_second, lines.append)
    shown = re.search(r"```text\n(AGENT.*?)\n```", CHAPTER.read_text(encoding="utf-8"), re.S)[1]
    assert shown in "\n".join(lines)
