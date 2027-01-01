"""Runs the tests of every chapter, each one by itself, because the chapters use the same file names."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
folders = [HERE / "tests", *sorted(folder.parent for folder in HERE.glob("ch*/tests"))]
failed = []
for folder in folders:
    print(f"\n{folder.relative_to(HERE)}", flush=True)
    if subprocess.run([sys.executable, "-m", "pytest", "-q", folder], cwd=HERE).returncode:
        failed.append(folder.name)
if failed:
    raise SystemExit(f"\nFAILED: {', '.join(failed)}")
print("\nAll tests passed.")
