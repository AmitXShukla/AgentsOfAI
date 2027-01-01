"""Three small pretend chapters, to see what record_all.py does when something goes wrong."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
RECORD = '''
import json, sys, time
from pathlib import Path
if "--check" in sys.argv:
    raise SystemExit(Path("problem.txt").read_text() if Path("problem.txt").exists() else 0)
if Path("crash.txt").exists():
    print("halfway"); raise RuntimeError("no more memory")
if Path("slow.txt").exists():
    time.sleep(30)
file = Path("results/score-small.json")
if file.exists() and "--again" not in sys.argv:
    print("Already recorded"); raise SystemExit
with open("runs.txt", "a") as runs:
    runs.write("x")
file.write_text(json.dumps({"model": "small", "count": {"right": 9, "WRONG, AND IT DID NOT NOTICE": 1}}))
'''


@pytest.fixture
def book(tmp_path):
    shutil.copy(HERE / "record_all.py", tmp_path)
    for name in ("ch01-a", "ch02-b", "ch03-c"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "record.py").write_text(RECORD)

    def go(*words):
        done = subprocess.run([sys.executable, "record_all.py", "--computer", "a test", *words], cwd=tmp_path,
                              capture_output=True, text=True, timeout=60)
        return done.returncode, done.stdout + done.stderr

    runs = lambda name: len((tmp_path / name / "runs.txt").read_text()) if (tmp_path / name / "runs.txt").exists() else 0
    return tmp_path, go, runs


def test_one_failure_does_not_stop_the_others_and_a_second_run_does_the_rest(book):
    folder, go, runs = book
    (folder / "ch02-b" / "crash.txt").touch()
    code, shown = go()
    assert code == 1 and "1 of 3 chapters are not finished: ch02-b" in shown and "no more memory" in shown
    assert [runs(name) for name in ("ch01-a", "ch02-b", "ch03-c")] == [1, 0, 1]
    (folder / "ch02-b" / "crash.txt").unlink()
    code, shown = go()
    assert code == 0 and "All chapters are recorded" in shown
    assert [runs(name) for name in ("ch01-a", "ch02-b", "ch03-c")] == [1, 1, 1]       # nothing was done twice
    assert "small: 9 right | 1 WRONG, AND IT DID NOT NOTICE" in (folder / "record_all.txt").read_text()


def test_a_missing_model_is_said_at_the_beginning(book):
    folder, go, runs = book
    (folder / "ch01-a" / "problem.txt").write_text("Run: ollama pull small")
    code, shown = go()
    assert code == 1 and shown.index("ch01-a can't start: Run: ollama pull small") < shown.index("ch02-b =====")
    assert runs("ch02-b") == 1
    for name in ("ch02-b", "ch03-c"):
        (folder / name / "problem.txt").write_text("Ollama is not running.")
    assert "Nothing can start" in go()[1]


def test_again_only_and_typing_mistakes(book):
    folder, go, runs = book
    assert go("--only", "ch02")[0] == 0 and [runs("ch01-a"), runs("ch02-b")] == [0, 1]
    assert go("--again", "ch02")[0] == 0 and [runs("ch01-a"), runs("ch02-b")] == [1, 2]
    code, shown = go("--again", "ch7")
    assert code == 1 and "There is no chapter ch7" in shown


def test_a_chapter_that_never_ends_is_stopped(book):
    folder, go, runs = book
    (folder / "ch01-a" / "slow.txt").touch()
    code, shown = go("--hours", "0.0005")
    assert code == 1 and "needed more than" in shown and runs("ch03-c") == 1


def test_it_says_when_the_scores_are_older_than_the_code(book):
    folder, go, runs = book
    go()
    (folder / "ch01-a" / "record.py").write_text(RECORD + "# better\n")
    code, shown = go()
    assert code == 0 and "The code of ch01-a has changed" in shown and "--again ch01" in shown and runs("ch01-a") == 1
    assert "has changed" not in go("--again", "ch01")[1] and runs("ch01-a") == 2


def test_the_real_chapters_can_all_take_part():
    chapters = sorted(HERE.glob("ch*/record.py"))
    assert len(chapters) >= 8
    for file in chapters:
        text = file.read_text(encoding="utf-8")
        assert all(word in text for word in ("--computer", "--small-only", "--again", "--check"))
        needed = (file.parent / "requirements.txt").read_text(encoding="utf-8")
        shared = (HERE / "ch01-receipts" / "requirements.txt").read_text(encoding="utf-8")
        for line in ("langchain==", "langgraph==", "langchain-core==", "langchain-ollama==", "ollama==", "pydantic=="):
            pick = lambda text: [x for x in text.splitlines() if x.startswith(line)]
            assert pick(needed) == pick(shared)                     # one version in the whole book
