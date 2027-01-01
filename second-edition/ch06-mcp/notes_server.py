"""An MCP server for your notes, a folder with .md files. It can add a new note, but it can't change an old one.

python notes_server.py home/notes
"""
import re
import sys
from datetime import date
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

FOLDER = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "home" / "notes").resolve()
NEW = "new notes.md"

server = MCPServer("notes", log_level="WARNING")
only_look = ToolAnnotations(read_only_hint=True)


@server.tool(annotations=only_look)
def search(words: str) -> str:
    """Find the user's own notes. Give one to three words. You get the whole text of the best three."""
    wanted, results = [word[:5] for word in re.findall(r"\w+", words.lower())], []
    for path in sorted(FOLDER.glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if points := sum(word in f"{path.stem} {text}".lower() for word in wanted):
            results.append((-points, path.name, text))
    return "\n\n".join(f"{name}:\n{text[:2000].strip()}" for _, name, text in sorted(results)[:3]) or "No note has these words."


@server.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False))
def add(text: str) -> str:
    """Add one new note for the user. Use it only if the user asks for a note."""
    with open(FOLDER / NEW, "a", encoding="utf-8") as file:
        file.write(f"\n- {date.today()}: {' '.join(text.split())[:500]}\n")
    return f"The note is in '{NEW}'."


if __name__ == "__main__":
    server.run()
