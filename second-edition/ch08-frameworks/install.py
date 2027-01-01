"""Installs the other three frameworks. Each one gets its own place in the folder envs.

python install.py           all three
python install.py adk       only this one: openai, adk or pydantic
"""
import subprocess
import sys
import venv
from pathlib import Path

HERE = Path(__file__).resolve().parent
OTHERS = ["openai", "adk", "pydantic"]


def python_of(name):
    """The Python that knows this framework, or None."""
    folder = HERE / "envs" / name
    file = folder / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if (folder / "ready.txt").exists() and file.exists():
        return str(file)
    return sys.executable if name == "langchain" else None              # LangChain is in the place of this chapter


def install(name):
    """Give back what went wrong, or an empty text."""
    folder = HERE / "envs" / name
    print(f"Installing {name}. This can take a few minutes.", flush=True)
    try:
        venv.create(folder, with_pip=True, clear=True)
        python = folder / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        done = subprocess.run([python, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", HERE / "frameworks" / f"{name}.txt"],
                              capture_output=True, encoding="utf-8", errors="replace", timeout=3600)
        if done.returncode:
            return (done.stderr.strip().splitlines() or ["pip did not say why"])[-1]
        test = subprocess.run([python, "-c", f"import with_{name}"], cwd=HERE, capture_output=True, encoding="utf-8", errors="replace")
        if test.returncode:
            return (test.stderr.strip().splitlines() or ["it does not start"])[-1]
    except (OSError, subprocess.SubprocessError) as error:
        return f"{type(error).__name__}: {error}"
    (folder / "ready.txt").write_text("installed\n", encoding="utf-8")
    return ""


if __name__ == "__main__":
    wanted = sys.argv[1:] or OTHERS
    if wrong := [name for name in wanted if name not in [*OTHERS, "langchain"]]:
        raise SystemExit(f"I don't know {', '.join(wrong)}. Choose from: {', '.join(OTHERS)}")
    failed = {name: reason for name in wanted if python_of(name) in (None, sys.executable) and (reason := install(name))}
    for name, reason in failed.items():
        print(f"{name} could not be installed: {reason}")
    print("Ready: " + ", ".join(name for name in ["langchain", *OTHERS] if python_of(name)))
    raise SystemExit(1 if failed else 0)
