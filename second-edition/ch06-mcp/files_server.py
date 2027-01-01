"""An MCP server for one folder with files. It can look, but it can't change anything.

python files_server.py home/files
"""
import re
import sys
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pypdf import PdfReader

FOLDER = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "home" / "files").resolve()
LONGEST = 6000                          # a small model can't read a whole book

server = MCPServer("files", log_level="WARNING")
only_look = ToolAnnotations(read_only_hint=True)


def open_file(path):
    if path.suffix.lower() == ".pdf":
        return "\n".join(page.extract_text() for page in PdfReader(path).pages)
    return path.read_text(encoding="utf-8", errors="replace")


def all_files():
    return [path for path in sorted(FOLDER.rglob("*")) if path.suffix.lower() in (".txt", ".md", ".pdf") and is_inside(path)]


def is_inside(path):
    """Is this file really in our folder? Tricks such as ../../secret.txt end here."""
    return path.resolve().is_relative_to(FOLDER) and path.is_file()


@server.tool(annotations=only_look)
def search(words: str) -> str:
    """Find documents such as receipts, contracts and insurance papers. Give one to three words."""
    wanted, results = [word[:5] for word in re.findall(r"\w+", words.lower())], []
    for path in all_files():
        text = f"{path.name}\n{open_file(path)}".lower()
        if points := sum(word in text for word in wanted):
            results.append((-points, str(path.relative_to(FOLDER))))
    return "\n".join(name for _, name in sorted(results)[:5]) or f"Nothing found. The files are: {', '.join(path.name for path in all_files()[:20])}"


@server.tool(annotations=only_look)
def read(name: str) -> str:
    """Read one document. Use a name from files_search."""
    path = FOLDER / name
    if not is_inside(path):
        return f"There is no file '{name}' in this folder. Call files_search first."
    return open_file(path)[:LONGEST]


if __name__ == "__main__":
    server.run()
