"""Does the whole morning round: get new openings, run the agent, open the page.

python morning.py --wishes my_wishes.toml
"""
import argparse
import subprocess
import sys
import webbrowser
from pathlib import Path

from agent import open_wishes

words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
words.add_argument("--wishes", default="my_wishes.toml")
chosen = words.parse_args()
wishes, here = open_wishes(chosen.wishes), Path(__file__).parent

if wishes["search"]:                    # if the website does not answer, go on with the saved files
    subprocess.run([sys.executable, here / "fetch.py", "--wishes", chosen.wishes])
subprocess.run([sys.executable, here / "agent.py", "--wishes", chosen.wishes], check=True)
webbrowser.open(wishes["page"].resolve().as_uri())
