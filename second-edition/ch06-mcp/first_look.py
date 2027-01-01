"""Talks to one MCP server without any AI."""
import asyncio
from pathlib import Path

from fastmcp import Client


async def main():
    async with Client(Path("files_server.py")) as client:
        for tool in await client.list_tools():
            print(f"{tool.name}: {tool.description}")
        answer = await client.call_tool("search", {"words": "washing machine"})
        print("\nThe answer:", answer.content[0].text)


asyncio.run(main())
